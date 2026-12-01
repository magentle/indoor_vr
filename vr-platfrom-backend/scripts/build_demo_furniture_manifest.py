"""Build the editable-furniture manifest for the bundled demo rooms.

Structure facts established from the assets:
  * 21 of 22 GLBs have a single scene root whose name equals the file name and
    whose translation is the room's place inside the reference building;
  * Bathroom_downstairs is exported flat: 80 scene roots, furniture and
    structure side by side (its furniture doors are siblings of the cabinet);
  * grouped furniture ("Bed_twin (1)" > LOD meshes + Pillow,
    "Workdesk (1)" > Drawer_*_parent > Drawer_*) is one editable unit;
  * structural pieces (walls, floor, ceiling, doors, windows, sockets,
    switches, kitchen casework, plumbing) share the same list.

Rules
  * the room root (name == scene id) and container nodes ("...Props",
    "Group", "Collection") are never units, but are still walked;
  * a furniture-name match captures the node and its whole subtree;
  * a structural match that is merely a part of a captured unit
    ("Cabinet_B_door_L" for "Cabinet_B") is attached to that unit so the
    piece travels with its parent instead of being stranded;
  * a mounted fixture exported as *sibling* nodes ("Lamp_chandelier" plus its
    five "Lamp_chandelier_shade_*", a fan's base/blades/lamps) is folded back
    into one unit, the one piece being a row and the rest its parts;
  * everything else is reported as unknown for review.

Poses are written in Unity coordinates because that is what `vr_furniture`
stores: the web client converts on the wire (planner useCollabSync
webTransform/serverToPlaced), Unity uses them directly.

Location
  Every unit carries a `nodePath` (child indices from the scene root, e.g.
  "0.3.1") and a `prefab` locator ("demopart:<scene>:<nodePath>"). Clients
  resolve the baked node from that path instead of matching names: glTFast
  instantiates one GameObject per glTF node and keeps the children order
  (verified in GameObjectInstantiator/GltfImport), and three.js GLTFLoader
  preserves the graph too, so the path is identical on both clients and
  immune to importers renaming nodes.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import struct
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = REPO_ROOT / "planner" / "public" / "assets" / "models"
DATA_DIR = REPO_ROOT / "data"
OUT_JSON = DATA_DIR / "demo_furniture_manifest.json"
OUT_REPORT = DATA_DIR / "demo_furniture_report.txt"
OUT_RULES = DATA_DIR / "demo_furniture_rules.json"

# ---------------------------------------------------------------- names

# Structural / fixed fittings: never editable, but their children are visited.
STRUCTURAL = [
    "wall", "floor", "ceiling", "roof", "stair", "railing", "handrail",
    "door", "window", "molding", "moulding", "trim", "baseboard", "skirting",
    "glass", "socket", "switch", "outlet", "breaker",
    "radiator", "vent", "duct", "pipe", "column", "beam", "pillar",
    "kitchen_counter", "kitchen_cabinet", "hood", "sink", "faucet", "tap",
    "toilet", "bathtub", "shower", "drain", "towel_hanging", "towel_holder",
    "towel_rail", "drying_rod", "soap_holder", "lightprobes", "anchor",
    "reflection", "nav_mesh", "collider", "cloth_hanger", "curtain_rail",
    "blind", "fireplace", "decal", "column_half", "visualizationhelper",
]
# Matched as whole tokens so "Frame_A" furniture is not swallowed.
STRUCTURAL_EXACT = {
    "frame", "frames", "panel", "panels",
    "area_light", "area", "light",
}

# Mounted furniture whose name also carries the surface it is mounted on:
# "Lamp_ceiling_spot", "Lamp_wall_shade", "CeilingFan_Blades". The STRUCTURAL
# list matches substrings and holds "ceiling", "wall" and "roof", so the scan
# below reads the *surface* as structure and never reaches FURNITURE's "lamp" —
# which is why every ceiling and wall lamp of a room came out structural: drawn
# as scenery, with no row, so no client could select or move it, while
# "Lamp_spot_A" (no such substring) stayed editable.
#
# Whole first tokens only: "OriginalLamps" is a container, and a name that
# merely contains "lamp" ("Cabinet_lamp_holder") is a part of something else.
MOUNTED_FURNITURE = {"lamp", "chandelier", "ceilingfan", "fan"}

# Loose furniture, appliances, decor and small props: editable.
FURNITURE = [
    "bed", "pillow", "mattress", "sofa", "couch", "armchair", "chair",
    "stool", "bench", "table", "desk", "shelf", "shelving", "bookcase",
    "wardrobe", "dresser", "nightstand", "chest", "cabinet",
    "fridge", "freezer", "stove", "oven", "microwave", "kettle", "toaster",
    "washing_machine", "dryer", "washing", "tv", "television", "monitor",
    "speaker", "computer", "laptop", "lamp", "chandelier", "candelabra",
    "plant", "pot", "vase", "jar", "bottle", "bowl", "plate", "dish",
    "cup", "mug", "teapot", "tray", "cutlery", "book", "magazine", "diary",
    "folder", "paper", "pencil", "brush", "toy", "game", "guitar", "piano",
    "carpet", "rug", "painting", "poster", "picture", "clock", "box",
    "crate", "basket", "bag", "luggage", "suitcase", "trashcan", "bin",
    "shoe", "hat", "clothes", "jeans", "shirt", "towel", "rag", "blanket",
    "cushion", "detergent", "laundry", "drying_cloth", "food", "snack",
    "fruit", "fan", "heater", "vacuum", "iron", "broom", "mop", "stroller",
    "mirror", "perfume", "cosmetic", "soap", "toothbrush", "medicine",
    "lotion", "painkiller", "barrel", "bucket", "pallet", "plank", "paint",
    "curtain", "frying_pan", "china_set", "cutting_board", "spatula",
    "spoon", "post_it", "toolbox", "can_",
]
# Whole-token furniture names the substring list would miss.
FURNITURE_EXACT = {"mat", "pen", "bin", "can"}

# Container nodes: never units themselves, children are still classified.
# The three exporter groups ("OriginalStructure"/"OriginalFurniture"/
# "OriginalLamps") are containers too: "OriginalLamps" would otherwise be
# captured whole (its name contains "lamp"), turning every ceiling lamp of a
# room into one editable prop.
CONTAINER = [
    "props", "group", "collection",
    "originalstructure", "originalfurniture", "originallamps",
]

# A shell node only travels with a furniture unit when its geometry is
# adjacent to the unit. Shared name prefixes are not ownership: "Stove_range_hood"
# shares the "Stove" prefix but sits above the hob with a 0.475 m vertical gap.
#
# Measured on the bundled catalogue: every genuine part (15 cabinet/wardrobe/
# fridge doors) overlaps its host on all three axes (gap == 0), while the hood
# is the only attachment with a real gap. The tolerance therefore only needs to
# absorb float noise, and is kept tight so a "close but separate" fitting is
# never dragged along.
MAX_PART_GAP_M = 0.25

# One fixture is routinely exported as several *sibling* nodes — a body, a
# shade, a set of bulbs — so `walk` (which captures a furniture node's subtree)
# never sees the pieces as one thing: a chandelier came out as six draggable
# objects, a ceiling fan as three, a three-spot track light as four, every wall
# and table lamp as two. Two pieces of one fixture cannot occupy the same space,
# so interpenetration is what merges them.
#
# Measured on the bundled shells: all 61 links of those 33 fixtures have a gap of
# exactly 0.000000 m, and the nearest pair that belongs to the same fixture
# without touching it (a fan's blades against its light kit) is 0.0416 m away.
# The tolerance therefore only has to absorb float noise — it is 250x tighter
# than MAX_PART_GAP_M, so two lamps standing near each other are never fused.
FIXTURE_CONTACT_M = 1e-3


def aabb_gap(a, b) -> float:
    """Largest per-axis separation of two world AABBs; 0 when they overlap."""
    return max(
        max(0.0, a[0][k] - b[1][k], b[0][k] - a[1][k]) for k in range(3)
    )


def part_is_adjacent(host_bounds, part_bounds) -> bool:
    """True when two world AABBs touch or nearly touch on every axis."""
    return aabb_gap(host_bounds, part_bounds) <= MAX_PART_GAP_M


LOD_NAME = re.compile(r"_LOD0*(\d+)$", re.IGNORECASE)
SUFFIX = re.compile(r"(\.\d+|\(\d+\))$")


def normalize(name: str) -> str:
    n = re.sub(r"[\s\-]+", "_", name.strip().lower())
    return n


def bare(name: str) -> str:
    """Normalized name without Blender's ".001" / "(1)" duplicate suffix."""
    n = normalize(name)
    while True:
        stripped = SUFFIX.sub("", n).rstrip("_")
        if stripped == n:
            return n
        n = stripped


def is_mounted_fixture(name: str) -> bool:
    """True when the thing *is* a lamp / chandelier / ceiling fan.

    This predicate answers both "is it furniture?" (see `classify`) and "may its
    pieces be folded back into one unit?" (see `merge_fixture_members`), so the
    rule lives in one place.
    """
    tokens = [t for t in bare(name).split("_") if t]
    return bool(tokens) and tokens[0] in MOUNTED_FURNITURE


def classify(name: str) -> str:
    """Return 'furniture', 'structural' or 'unknown'."""
    n = bare(name)
    tokens = [t for t in n.split("_") if t]
    # What a thing *is* outranks the surface it hangs on, so the first token gets
    # to speak before the structural substrings below can answer for it.
    if is_mounted_fixture(name):
        return "furniture"
    for key in STRUCTURAL:
        if key in n:
            return "structural"
    if n in STRUCTURAL_EXACT or any(t in STRUCTURAL_EXACT for t in tokens):
        return "structural"
    for key in FURNITURE:
        if key in n:
            return "furniture"
    if n in FURNITURE_EXACT or any(t in FURNITURE_EXACT for t in tokens):
        return "furniture"
    return "unknown"


def is_container(name: str, scene_id: str) -> bool:
    n = bare(name)
    if n == bare(scene_id):
        return True
    return any(key in n for key in CONTAINER)


# ---------------------------------------------------------------- math

def mat_identity():
    return [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]


def mat_mul(a, b):
    out = [0.0] * 16
    for c in range(4):
        for r in range(4):
            out[c * 4 + r] = sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4))
    return out


def mat_from_trs(t, r, s):
    x, y, z, w = r
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    return [
        (1 - 2 * (yy + zz)) * s[0], (2 * (xy + wz)) * s[0], (2 * (xz - wy)) * s[0], 0,
        (2 * (xy - wz)) * s[1], (1 - 2 * (xx + zz)) * s[1], (2 * (yz + wx)) * s[1], 0,
        (2 * (xz + wy)) * s[2], (2 * (yz - wx)) * s[2], (1 - 2 * (xx + yy)) * s[2], 0,
        t[0], t[1], t[2], 1,
    ]


def local_matrix(node):
    if "matrix" in node:
        return [float(v) for v in node["matrix"]]
    t = [float(v) for v in node.get("translation", [0, 0, 0])]
    r = [float(v) for v in node.get("rotation", [0, 0, 0, 1])]
    s = [float(v) for v in node.get("scale", [1, 1, 1])]
    return mat_from_trs(t, r, s)


def mat_to_trs(m):
    t = (m[12], m[13], m[14])
    sx = math.sqrt(m[0] ** 2 + m[1] ** 2 + m[2] ** 2)
    sy = math.sqrt(m[4] ** 2 + m[5] ** 2 + m[6] ** 2)
    sz = math.sqrt(m[8] ** 2 + m[9] ** 2 + m[10] ** 2)
    if sx == 0 or sy == 0 or sz == 0:
        return t, (0.0, 0.0, 0.0, 1.0), (sx, sy, sz)
    r = [
        m[0] / sx, m[1] / sx, m[2] / sx,
        m[4] / sy, m[5] / sy, m[6] / sy,
        m[8] / sz, m[9] / sz, m[10] / sz,
    ]
    trace = r[0] + r[4] + r[8]
    if trace > 0:
        s = math.sqrt(trace + 1.0) * 2
        q = [(r[7] - r[5]) / s, (r[2] - r[6]) / s, (r[3] - r[1]) / s, 0.25 * s]
    elif r[0] > r[4] and r[0] > r[8]:
        s = math.sqrt(1.0 + r[0] - r[4] - r[8]) * 2
        q = [0.25 * s, (r[1] + r[3]) / s, (r[2] + r[6]) / s, (r[7] - r[5]) / s]
    elif r[4] > r[8]:
        s = math.sqrt(1.0 + r[4] - r[0] - r[8]) * 2
        q = [(r[1] + r[3]) / s, 0.25 * s, (r[5] + r[7]) / s, (r[2] - r[6]) / s]
    else:
        s = math.sqrt(1.0 + r[8] - r[0] - r[4]) * 2
        q = [(r[2] + r[6]) / s, (r[5] + r[7]) / s, 0.25 * s, (r[3] - r[1]) / s]
    n = math.sqrt(sum(v * v for v in q)) or 1.0
    q = [v / n for v in q]
    if q[3] < 0:
        q = [-v for v in q]
    return t, tuple(q), (sx, sy, sz)


FRAME_MIN_NAME = "__RoomFrameMin"
FRAME_MAX_NAME = "__RoomFrameMax"


def room_frame_origin(nodes) -> list[float] | None:
    """The shell origin both clients re-centre a room onto, or None.

    A complete export carries an explicit `__RoomFrameMin`/`__RoomFrameMax`
    pair, and both clients prefer it over the geometry bounds: planner
    `inspectRoomModel` (planner/src/scene/roomModel.ts) reads the two nodes'
    world positions, and Unity does the same. The origin is that box's centre in
    x/z and its **floor** (min) y — the frame's floor is the room's walking
    surface, which is why decorations hanging below it, wall thickness and
    basement stairs must not shift the origin.

    This matters for the poses below: the geometric AABB bottom of a framed
    export is the *floor slab's underside* (0.5 m under the walking surface),
    so measuring poses from it lifted every preset prop of a formal room by
    that thickness while `#/demo` — where the props are still baked into the
    shell — stayed flush with the floor.
    """
    frame_min = frame_max = None
    for node in nodes:
        if node["name"] == FRAME_MIN_NAME:
            frame_min = node["matrix"]
        elif node["name"] == FRAME_MAX_NAME:
            frame_max = node["matrix"]
    if frame_min is None or frame_max is None:
        return None
    return [
        (frame_min[12] + frame_max[12]) * 0.5,
        min(frame_min[13], frame_max[13]),
        (frame_min[14] + frame_max[14]) * 0.5,
    ]


def gltf_to_unity_trs(matrix, lo, hi, origin):
    """Turn a unit's node matrix + geometry box into a Unity room-local pose.

    Position is the bottom-centre of the geometry box, not the node
    translation: flat exports (Bathroom_downstairs) carry world-space vertices
    with an identity node matrix, so only the geometry knows where the piece
    actually sits. `origin` is the point in glTF space both clients re-centre
    the shell onto (`room_frame_origin`, falling back to the geometric
    bottom-centre for exports without a frame), so poses end up room-local.
    """
    _, q, s = mat_to_trs(matrix)
    cx = (lo[0] + hi[0]) * 0.5
    cy = lo[1]
    cz = (lo[2] + hi[2]) * 0.5
    pos = [
        round(-(cx - origin[0]), 4),
        round(cy - origin[1], 4),
        round(cz - origin[2], 4),
    ]
    rot = [round(q[0], 5), round(-q[1], 5), round(-q[2], 5), round(q[3], 5)]
    scl = [round(v, 4) for v in s]
    return pos, rot, scl


def unit_key(name: str, dup: int) -> str:
    """Scene-level unit key: node name, plus "#k" when the name repeats."""
    return name if dup <= 1 else f"{name}#{dup}"


def unit_id(scene_id: str, key: str) -> str:
    """Scene-level id. The room seeder prefixes the room so that `vr_furniture
    .object_id` stays unique when several rooms share one demo scene."""
    return f"demo:{scene_id}:{key}"


PREFAB_PREFIX = "demopart:"


def node_path(path: tuple[int, ...]) -> str:
    return ".".join(str(step) for step in path)


def node_prefab(scene_id: str, path: tuple[int, ...]) -> str:
    """Client locator for a node baked into the room shell.

    `vr_furniture.prefab_name` is the only string besides `object_id` that
    reaches the clients, so the node path travels there. Web and VR both
    resolve it by walking child indices from the instantiated scene root.
    """
    return f"{PREFAB_PREFIX}{scene_id}:{node_path(path)}"


# ---------------------------------------------------------------- walk

def read_json(path: Path):
    data = path.read_bytes()
    if data[:4] != b"glTF":
        raise ValueError("not a GLB")
    chunk_len = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20:20 + chunk_len])


def collect(j, index, parent_matrix, out, hidden=False):
    """Flatten the graph, recording world matrices, parents and LOD hiding."""
    node = j["nodes"][index]
    name = node.get("name", f"node{index}")
    match = LOD_NAME.search(name)
    if match and int(match.group(1)) > 0:
        hidden = True  # both clients hide every LOD beyond the first
    world = mat_mul(parent_matrix, local_matrix(node))
    out.append(
        {
            "index": index,
            "name": name,
            "matrix": world,
            "mesh": node.get("mesh"),
            "hidden": hidden,
            "children": list(node.get("children", [])),
        }
    )
    for child in node.get("children", []):
        collect(j, child, world, out, hidden)


def subtree_aabb(j, by_index, root_index):
    """World AABB of the visible geometry under one node.

    Positions come from geometry rather than node transforms because
    Bathroom_downstairs is exported flat with world-space vertices and no node
    TRS at all; both clients can recompute the same box from the loaded shell.
    """
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    stack = [root_index]
    while stack:
        node = by_index[stack.pop()]
        if node["hidden"]:
            continue
        if node["mesh"] is not None:
            mesh = j["meshes"][node["mesh"]]
            m = node["matrix"]
            for prim in mesh.get("primitives", []):
                acc = j["accessors"][prim["attributes"]["POSITION"]]
                amin, amax = acc.get("min"), acc.get("max")
                if not amin or not amax:
                    continue
                for i in range(8):
                    p = [
                        amin[0] if (i & 1) == 0 else amax[0],
                        amin[1] if (i & 2) == 0 else amax[1],
                        amin[2] if (i & 4) == 0 else amax[2],
                    ]
                    w = [
                        m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12],
                        m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13],
                        m[2] * p[0] + m[6] * p[1] + m[10] * p[2] + m[14],
                    ]
                    for k in range(3):
                        lo[k] = min(lo[k], w[k])
                        hi[k] = max(hi[k], w[k])
        stack.extend(node["children"])
    return lo, hi


def aabb_of(j, nodes):
    """World-space AABB of the visible meshes, matching both clients:
    three.js Box3.setFromObject and Unity Renderer.bounds both build it from
    per-mesh geometry bounds, and both skip the hidden LOD children."""
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    for node in nodes:
        if node["hidden"] or node["mesh"] is None:
            continue
        mesh = j["meshes"][node["mesh"]]
        m = node["matrix"]
        for prim in mesh.get("primitives", []):
            acc = j["accessors"][prim["attributes"]["POSITION"]]
            amin, amax = acc.get("min"), acc.get("max")
            if not amin or not amax:
                continue
            for i in range(8):
                p = [
                    amin[0] if (i & 1) == 0 else amax[0],
                    amin[1] if (i & 2) == 0 else amax[1],
                    amin[2] if (i & 4) == 0 else amax[2],
                ]
                w = [
                    m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12],
                    m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13],
                    m[2] * p[0] + m[6] * p[1] + m[10] * p[2] + m[14],
                ]
                for k in range(3):
                    lo[k] = min(lo[k], w[k])
                    hi[k] = max(hi[k], w[k])
    if lo[0] is math.inf:
        return [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
    return lo, hi


def fixture_groups(group, boxes) -> list[list[dict]]:
    """Split one sibling set into the fixtures it really is.

    `boxes` maps a unit's `nodeIndex` to its world AABB. Two pieces join when
    they interpenetrate, and the relation is closed transitively — a fan's
    blades touch the hub but sit 4.4 cm above the light kit, and a track light's
    end spots are 28 cm apart with the rail between them, so comparing each
    piece against an anchor alone would leave those behind.
    """
    root = {unit["nodeIndex"]: unit["nodeIndex"] for unit in group}

    def find(x):
        while root[x] != x:
            root[x] = root[root[x]]
            x = root[x]
        return x

    for i, a in enumerate(group):
        for b in group[i + 1:]:
            if aabb_gap(boxes[a["nodeIndex"]], boxes[b["nodeIndex"]]) > FIXTURE_CONTACT_M:
                continue
            root[find(a["nodeIndex"])] = root[find(b["nodeIndex"])]

    out = {}
    for unit in group:
        out.setdefault(find(unit["nodeIndex"]), []).append(unit)
    return list(out.values())


def fixture_anchor(pieces, boxes):
    """The piece that keeps the row: the one whose geometry reaches lowest.

    Ties keep the earlier node. Rounded before comparing so the choice cannot
    flip on sub-millimetre float noise — a frozen catalogue must stay frozen.
    """
    return min(pieces, key=lambda u: (round(boxes[u["nodeIndex"]][0][1], 4), u["nodeIndex"]))


def merge_fixture_members(j, nodes, by_index, units) -> tuple[dict[str, dict], int]:
    """Fold the sibling pieces of one mounted fixture into a single unit.

    `walk` captures a furniture node together with its whole subtree, which is
    enough for the models that nest their parts ("Bed_twin (1)" > "Pillow") but
    not for the flat exports, where a fixture's body, shade and bulbs are
    *siblings*: each piece became a row of its own, so one chandelier took six
    drags to move, three rows to delete.

    Two pieces of one fixture cannot occupy the same space, so interpenetration
    decides (see FIXTURE_CONTACT_M). The scope is deliberately limited to mounted
    fixtures: interpenetrating furniture siblings are the norm here — a book on
    its shelf, a magazine on a table, a chair pushed under a desk, 375 such pairs
    across the bundled shells — so a general rule would fuse a bookcase into its
    books.

    Connectivity is transitive, not per-piece: a fan's blades touch the hub but
    not its light kit 4.4 cm below, and a track light's end spots are 28 cm apart
    with the rail between them.

    The piece the fixture keeps as its row is the one that reaches **lowest**
    (ties: the earlier node), not the one the walk met first. Both clients build
    a prop's frame from the *primary node's* geometry bottom-centre
    (`detachBakedProp` in planner/src/scene/DemoFurniture.tsx,
    `TryMaterializeDemoFurniture` in Unity), and the row's `pos` — which also
    places the hit box, the selected outline, the rotate disc and the distance
    lines — is that same point. Anchoring a ceiling ball lamp to its ceiling rose
    would put the pivot at the *top* of the ball hanging under it, 0.227 m away
    from everything the user sees and clicks. Anchoring to the lowest piece keeps
    `pos` the prop's visual bottom, like every other row; and because that piece
    already had a row, a room's existing rows keep their ids, locators and poses
    when the seeder reconciles them — only the absorbed pieces disappear.

    Returns `({bare name of an absorbed piece: the unit it went to}, absorbed
    count)`, so the caller can point part attachment at the surviving unit.
    """
    parent_of = {}
    for node in nodes:
        for child in node["children"]:
            parent_of[child] = node["index"]

    siblings = {}
    for unit in units:
        if is_mounted_fixture(unit["name"]):
            siblings.setdefault(parent_of.get(unit["nodeIndex"]), []).append(unit)

    boxes = {}
    for group in siblings.values():
        if len(group) < 2:
            continue
        for unit in group:
            boxes[unit["nodeIndex"]] = subtree_aabb(j, by_index, unit["nodeIndex"])

    rehomed: dict[str, dict] = {}
    absorbed: list[dict] = []
    for group in siblings.values():
        if len(group) < 2:
            continue
        for pieces in fixture_groups(group, boxes):
            if len(pieces) < 2:
                continue
            anchor = fixture_anchor(pieces, boxes)
            for piece in pieces:
                if piece is anchor:
                    continue
                # The piece's pose is already computed for the row it was going
                # to be; as a part it is only documentation, because both clients
                # re-express a part's world matrix in the fixture's frame.
                anchor["parts"].append(
                    {
                        "nodeIndex": piece["nodeIndex"],
                        "nodePath": piece["nodePath"],
                        "prefab": piece["prefab"],
                        "name": piece["name"],
                        "pos": piece["pos"],
                        "rot": piece["rot"],
                        "scale": piece["scale"],
                    }
                )
                # A piece can have parts of its own (a nested door, a removable
                # cover). They are the fixture's now, or they would be orphaned
                # and silently dropped from the manifest.
                anchor["parts"].extend(piece["parts"])
                rehomed.setdefault(bare(piece["name"]), anchor)
                absorbed.append(piece)

    # Identity, not nodeIndex: the caller needs the surviving units only, and two
    # rooms are built in one run, so a stale nodeIndex must never remove a row.
    dropped = {id(u) for u in absorbed}
    units[:] = [u for u in units if id(u) not in dropped]
    return rehomed, len(absorbed)


def build(path: Path, scene_id: str):
    j = read_json(path)
    nodes = []
    for root in j["scenes"][j.get("scene", 0)]["nodes"]:
        collect(j, root, mat_identity(), nodes)
    by_index = {n["index"]: n for n in nodes}
    lo, hi = aabb_of(j, nodes)
    # Poses are room-local to whatever the clients re-centre the shell on, so
    # the origin must be that same point — the exported frame when there is one.
    origin = room_frame_origin(nodes) or [
        (lo[0] + hi[0]) * 0.5,
        lo[1],
        (lo[2] + hi[2]) * 0.5,
    ]

    units = []           # captured furniture units
    unit_by_bare = {}    # bare name -> unit, for part attachment
    report = {"units": 0, "structural": 0, "attached": 0, "fixtureParts": 0, "unknown": []}

    captured_roots = set()

    seen = {}
    path_by_index = {}

    def walk(index, parent_name="", path=()):
        node = by_index[index]
        name = node["name"]
        path_by_index[index] = path
        # Split mesh primitives become child objects that repeat the parent's
        # name; counting them would desync the clients' ids, so they are
        # skipped (and only their own subtree still contributes).
        if name == parent_name:
            dup = 0
        else:
            seen[name] = seen.get(name, 0) + 1
            dup = seen[name]
        if is_container(name, scene_id):
            for position, c in enumerate(node["children"]):
                walk(c, name, path + (position,))
            return
        kind = classify(name)
        if kind == "furniture":
            lo_b, hi_b = subtree_aabb(j, by_index, index)
            pos, rot, scl = gltf_to_unity_trs(node["matrix"], lo_b, hi_b, origin)
            key = unit_key(name, max(dup, 1))
            unit = {
                "unitKey": key,
                "objectId": unit_id(scene_id, key),
                "prefab": node_prefab(scene_id, path),
                "nodePath": node_path(path),
                "nodeIndex": index,
                "name": name,
                "category": bare(name),
                "pos": pos,
                "rot": rot,
                "scale": scl,
                "parts": [],
            }
            units.append(unit)
            captured_roots.add(index)
            unit_by_bare.setdefault(bare(name), unit)
            report["units"] += 1
            return
        if kind == "structural":
            report["structural"] += 1
        else:
            report["unknown"].append(name)
        for position, c in enumerate(node["children"]):
            walk(c, name, path + (position,))

    for position, root in enumerate(j["scenes"][j.get("scene", 0)]["nodes"]):
        walk(root, "", (position,))

    # Before the structural pass, fold the sibling pieces of one mounted fixture
    # back into the single thing it is. Doing it first matters: the pass below
    # looks units up by bare name, and a face whose name starts with an absorbed
    # piece's (`Lamp_ceiling_ball_glass` under the `Lamp_ceiling_ball` rose) has
    # to find the surviving unit, not the row that just went away.
    rehomed, absorbed = merge_fixture_members(j, nodes, by_index, units)
    report["fixtureParts"] = absorbed
    if absorbed:
        unit_by_bare = {}
        for unit in units:  # walk order, so the first claimant still wins
            unit_by_bare.setdefault(bare(unit["name"]), unit)
        unit_by_bare.update(rehomed)

    # Attach structural parts whose bare name extends a captured unit's name,
    # e.g. "Cabinet_B_door_L" -> unit "Cabinet_B". Without this the door would
    # be stranded in place while its cabinet moves.
    for node in nodes:
        if node["index"] in captured_roots:
            continue
        if any(anc in captured_roots for anc in _ancestors(node, by_index)):
            continue
        if classify(node["name"]) == "furniture":
            continue
        n = bare(node["name"])
        path = path_by_index.get(node["index"])
        if path is None:
            continue  # inside a captured unit's subtree, nothing to attach
        for cut in range(len(n.split("_")) - 1, 0, -1):
            prefix = "_".join(n.split("_")[:cut])
            unit = unit_by_bare.get(prefix)
            if unit and unit["nodeIndex"] != node["index"]:
                lo_p, hi_p = subtree_aabb(j, by_index, node["index"])
                # A shared name prefix is not ownership: distance is.
                unit_node = by_index[unit["nodeIndex"]]
                lo_u, hi_u = subtree_aabb(j, by_index, unit["nodeIndex"])
                if not part_is_adjacent((lo_u, hi_u), (lo_p, hi_p)):
                    continue
                pos, rot, scl = gltf_to_unity_trs(node["matrix"], lo_p, hi_p, origin)
                unit["parts"].append(
                    {
                        "nodeIndex": node["index"],
                        "nodePath": node_path(path),
                        "prefab": node_prefab(scene_id, path),
                        "name": node["name"],
                        "pos": pos,
                        "rot": rot,
                        "scale": scl,
                    }
                )
                report["attached"] += 1
                break

    units.sort(key=lambda u: u["nodeIndex"])
    return units, report, len(nodes), origin, [hi[k] - lo[k] for k in range(3)]


def _ancestors(node, by_index):
    """Node indices whose subtree contains `node` (parent walk)."""
    parents = {}
    for n in by_index.values():
        for c in n["children"]:
            parents[c] = n["index"]
    chain = []
    cur = node["index"]
    while cur in parents:
        cur = parents[cur]
        chain.append(cur)
    return chain


def build_manifest():
    """Rebuild the whole catalogue in memory.

    Returns `(manifest, lines, total, failures)` where `manifest` maps each
    scene id to its `file` / `shellOriginGlb` / `shellSizeGlb` / `items`, `lines`
    are the per-scene report lines, `total` is the number of editable units and
    `failures` maps a scene id to the error that stopped its build (so callers
    such as `--check` can show the root cause instead of a bare absence). No
    file is touched here; writing is `write_outputs`' job.

    `shellOriginGlb` is the point the clients re-centre the shell on and the
    point every `items[].pos` is relative to (the exported room frame when
    there is one, see `room_frame_origin`); `shellSizeGlb` is the raw glTF
    geometry extent, which for a framed export is larger than the room — the
    AABB covers the floor slab and any decoration outside the frame.
    """
    manifest = {}
    lines = []
    failures = {}
    total = 0
    for path in sorted(MODELS_DIR.glob("*.glb")):
        scene_id = path.stem
        try:
            units, report, node_count, origin, size = build(path, scene_id)
        except Exception as exc:  # noqa: BLE001 - report and continue
            failures[scene_id] = str(exc)
            lines.append(f"{scene_id:24s} FAILED {exc}")
            continue
        manifest[scene_id] = {
            "file": path.name,
            "shellOriginGlb": [round(v, 4) for v in origin],
            "shellSizeGlb": [round(v, 4) for v in size],
            "items": units,
        }
        total += len(units)
        lines.append(
            f"{scene_id:24s} units={len(units):3d} structural={report['structural']:3d} "
            f"attachedParts={report['attached']:3d} fixtureParts={report['fixtureParts']:3d} "
            f"unknown={len(report['unknown']):3d} "
            f"nodes={node_count} shell={size[0]:.2f}x{size[1]:.2f}x{size[2]:.2f}"
        )
        if report["unknown"]:
            lines.append("      unknown: " + ", ".join(sorted(set(report["unknown"]))[:12]))
    return manifest, lines, total, failures


def _id_duplicates(manifest):
    """objectIds land in a UNIQUE column: duplicates would break the seeder."""
    dupes = []
    for scene, data in manifest.items():
        seen_ids = {}
        for it in data["items"]:
            seen_ids[it["objectId"]] = seen_ids.get(it["objectId"], 0) + 1
        for oid, count in seen_ids.items():
            if count > 1:
                dupes.append(f"{oid} x{count}")
    return dupes


def _bad_node_paths(manifest):
    """Node paths are the clients' lookup key, so they must be distinct.

    A node and its ancestor would collide when the client hides the node.
    """
    bad_paths = []
    for scene, data in manifest.items():
        seen_paths = {}
        for it in data["items"]:
            path = it.get("nodePath")
            if not path:
                bad_paths.append(f"{scene}/{it['unitKey']}: empty path")
                continue
            seen_paths[path] = seen_paths.get(path, 0) + 1
        for path, count in seen_paths.items():
            if count > 1:
                bad_paths.append(f"{scene}/{path} x{count}")
    return bad_paths


def _report_tail(manifest, total):
    """Trailing report lines: id uniqueness, node-path uniqueness, totals."""
    lines = [""]
    dupes = _id_duplicates(manifest)
    if dupes:
        lines.append(f"!! DUPLICATE IDS: {len(dupes)}")
        lines.extend(f"   {d}" for d in dupes[:20])
    else:
        lines.append("id uniqueness: OK")

    bad_paths = _bad_node_paths(manifest)
    if bad_paths:
        lines.append(f"!! BAD NODE PATHS: {len(bad_paths)}")
        lines.extend(f"   {b}" for b in bad_paths[:20])
    else:
        lines.append("node path uniqueness: OK")

    lines.append(f"TOTAL editable units: {total} across {len(manifest)} rooms")
    return lines


def write_outputs(manifest, lines, total):
    """Persist the catalogue, the rules snapshot and the text report."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    OUT_RULES.write_text(
        json.dumps(
            {
                "structural": STRUCTURAL,
                "structuralExact": sorted(STRUCTURAL_EXACT),
                "furniture": FURNITURE,
                "furnitureExact": sorted(FURNITURE_EXACT),
                "container": CONTAINER,
                "mountedFurniture": sorted(MOUNTED_FURNITURE),
                "maxPartGapM": MAX_PART_GAP_M,
                "fixtureContactM": FIXTURE_CONTACT_M,
                "lodNamePattern": LOD_NAME.pattern,
                "suffixPattern": SUFFIX.pattern,
                "idPrefix": "demo:",
                "prefabPrefix": PREFAB_PREFIX,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    OUT_REPORT.write_text(
        "\n".join(lines + _report_tail(manifest, total)), encoding="utf-8"
    )


def _diff_items(scene, fresh_items, disk_items):
    """Field-level differences between a rebuilt scene and the committed one."""
    out = []
    if len(fresh_items) != len(disk_items):
        out.append(
            f"{scene}.items: count expected={len(fresh_items)} "
            f"found={len(disk_items)}"
        )
    for i, (fresh, disk) in enumerate(zip(fresh_items, disk_items)):
        if fresh == disk:
            continue
        keys = list(fresh) + [k for k in disk if k not in fresh]
        for key in keys:
            if fresh.get(key) != disk.get(key):
                out.append(
                    f"{scene}.items[{i}] ({fresh.get('unitKey')}).{key}: "
                    f"expected={fresh.get(key)!r} found={disk.get(key)!r}"
                )
    if not out:
        out.append(f"{scene}.items: entry lists differ")
    return out


def _diff_catalogues(fresh, on_disk, failures=None):
    """Human-readable field-level diff between a rebuild and the disk JSON.

    `failures` maps a scene id to its rebuild error: a GLB that failed to build
    is absent from `fresh`, so naming the root cause here distinguishes "the
    asset could not be processed" from "the asset is genuinely gone".
    """
    failures = failures or {}
    diffs = []
    fresh_scenes = set(fresh)
    disk_scenes = set(on_disk)
    reported = set()

    for scene in sorted(disk_scenes - fresh_scenes):
        reported.add(scene)
        if scene in failures:
            diffs.append(f"scene {scene}: rebuild FAILED ({failures[scene]})")
        else:
            diffs.append(f"scene {scene}: in manifest but no matching GLB on disk")
    for scene in sorted(fresh_scenes - disk_scenes):
        reported.add(scene)
        diffs.append(f"scene {scene}: GLB present but missing from the manifest")

    # A brand-new GLB that also fails to build is in neither set; surface it too.
    for scene in sorted(set(failures) - reported):
        diffs.append(f"scene {scene}: rebuild FAILED ({failures[scene]})")

    for scene in sorted(fresh_scenes & disk_scenes):
        expected = fresh[scene]
        found = on_disk[scene]
        if found.get("file") != expected["file"]:
            diffs.append(
                f"scene {scene}.file: expected={expected['file']!r} "
                f"found={found.get('file')!r}"
            )
        for key in ("shellOriginGlb", "shellSizeGlb"):
            if found.get(key) != expected[key]:
                diffs.append(
                    f"scene {scene}.{key}: expected={expected[key]} "
                    f"found={found.get(key)}"
                )
        if found.get("items") != expected["items"]:
            diffs.extend(
                _diff_items(scene, expected["items"], found.get("items", []))
            )
    return diffs


def check(manifest, total, failures=None):
    """Compare a fresh rebuild with the committed JSON; write nothing.

    Returns the process exit code: 0 when the catalogue is current, 1 when it is
    not (or when the file is missing, unreadable or malformed). The first line of
    every failure is a single, traceback-free `check FAILED:` message so CI logs
    stay readable; a stale catalogue then lists up to 20 indented field-level
    differences.
    """
    if not OUT_JSON.exists():
        print(f"check FAILED: {OUT_JSON} is missing; run the generator first")
        return 1
    try:
        on_disk = json.loads(OUT_JSON.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(
            f"check FAILED: {OUT_JSON.name} is not valid JSON ({exc}); "
            f"run the generator to rebuild it"
        )
        return 1
    except OSError as exc:
        print(
            f"check FAILED: cannot read {OUT_JSON.name} ({exc}); "
            f"run the generator to rebuild it"
        )
        return 1

    diffs = _diff_catalogues(manifest, on_disk, failures)
    if not diffs:
        print(
            f"check OK: {OUT_JSON.name} matches a fresh rebuild "
            f"({len(manifest)} rooms, {total} units)"
        )
        return 0
    print(
        f"check FAILED: {OUT_JSON.name} is stale vs a fresh rebuild of the GLBs "
        f"({len(diffs)} difference(s))"
    )
    for line in diffs[:20]:
        print(f"  {line}")
    if len(diffs) > 20:
        print(f"  ... {len(diffs) - 20} more")
    return 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Build (or --check) the demo furniture catalogue."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help=(
            "verify the committed manifest against a fresh in-memory rebuild "
            "and write nothing; exit 1 if it is stale"
        ),
    )
    args = parser.parse_args(argv)

    manifest, lines, total, failures = build_manifest()
    if args.check:
        return check(manifest, total, failures)

    write_outputs(manifest, lines, total)
    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
