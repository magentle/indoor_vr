"""Regression guards for the baked demo furniture catalogue.

The clients resolve every editable prop from `data/demo_furniture_manifest.json`
by child-index path, and they group a prop together with its `parts` into one
draggable object. Both facts make two kinds of catalogue bug silently visible
only in the UI:

* a container node captured as a single unit ("OriginalLamps" swallowed every
  ceiling lamp of a room into one prop that could not be placed sensibly);
* a fixed fitting attached by name prefix to an unrelated unit
  ("Stove_range_hood" travelled with a "Stove" it hangs a metre above).

These tests run against the committed JSON so a regeneration that reintroduces
either bug fails here instead of in the headset.
"""
from __future__ import annotations

import importlib.util
import json
import math
import re
import struct
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MANIFEST = REPO_ROOT / "data" / "demo_furniture_manifest.json"
GENERATOR = REPO_ROOT / "scripts" / "build_demo_furniture_manifest.py"

# Containers the extractor emits: they must be walked through, never captured.
CONTAINER_NAMES = {
    "originallamps",
    "originalfurniture",
    "originalstructure",
    "props",
    "group",
    "collection",
}

# Nodes that are fixed fittings, never editable furniture.
STRUCTURAL_FITTINGS = ("hood",)


@pytest.fixture(scope="module")
def manifest() -> dict:
    assert MANIFEST.exists(), f"catalogue missing: {MANIFEST}"
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def _units(manifest: dict):
    for scene, data in manifest.items():
        for item in data["items"]:
            yield scene, item


def _normalized(name: str) -> str:
    return name.strip().lower().replace(" ", "_").replace("-", "_")


def test_container_nodes_are_never_units(manifest):
    """A container (notably OriginalLamps) must be split into its children."""
    offenders = [
        f"{scene}/{item['unitKey']}"
        for scene, item in _units(manifest)
        if _normalized(item["name"]) in CONTAINER_NAMES
    ]
    assert not offenders, (
        "container nodes captured as editable units: " + ", ".join(offenders)
    )


def test_no_structure_prefab_is_a_unit(manifest):
    """Every unit prefab must point at a node the clients can detach."""
    for scene, item in _units(manifest):
        assert item["prefab"].startswith("demopart:"), item["prefab"]
        assert item["nodePath"], f"{scene}/{item['unitKey']} has no nodePath"
        assert item["nodePath"].split(".")[0].isdigit(), item["nodePath"]


def test_fixed_fittings_are_not_attached_as_parts(manifest):
    """A hood is a fixed fitting: never a part of the stove below it."""
    offenders = [
        f"{scene}/{item['unitKey']} <- {part['name']}"
        for scene, item in _units(manifest)
        for part in item["parts"]
        if any(token in part["name"].lower() for token in STRUCTURAL_FITTINGS)
    ]
    assert not offenders, "fixed fitting attached to a unit: " + ", ".join(offenders)


def test_fixed_fittings_are_not_units_either(manifest):
    offenders = [
        f"{scene}/{item['unitKey']}"
        for scene, item in _units(manifest)
        if any(token in item["name"].lower() for token in STRUCTURAL_FITTINGS)
    ]
    assert not offenders, "fixed fitting exported as a unit: " + ", ".join(offenders)


def test_parts_are_adjacent_to_their_host(manifest):
    """Ownership comes from geometry, not from a shared name prefix.

    The builder attaches a shell node to a unit only when their world AABBs
    touch (per axis, `MAX_PART_GAP_M` in build_demo_furniture_manifest.py). The
    catalogue stores bottom-centre poses rather than boxes, so this asserts the
    weaker property that survives serialisation: a part must not sit in a
    different half of the room from its host. A fitting that hangs above its
    host (the old hood problem, 1.59 m) fails; a flush door never does.
    """
    limit = 1.0
    violations = []
    for scene, item in _units(manifest):
        host = item["pos"]
        for part in item["parts"]:
            gap = max(abs(part["pos"][k] - host[k]) for k in range(3))
            if gap > limit:
                violations.append(
                    f"{scene}/{item['unitKey']} <- {part['name']} gap={gap:.3f}"
                )
    assert not violations, "part too far from its host: " + "; ".join(violations)


def test_parts_have_their_own_node_path(manifest):
    """A part must address a different node than its host, or hiding collides."""
    for scene, item in _units(manifest):
        for part in item["parts"]:
            assert part["nodePath"] != item["nodePath"], (
                f"{scene}/{item['unitKey']} part {part['name']} reuses the host path"
            )
            assert part["nodeIndex"] != item["nodeIndex"]
            assert part["prefab"] != item["prefab"]


def test_known_parts_are_still_attached(manifest):
    """The adjacency guard must not strip genuine parts (cabinet/fridge doors)."""
    attached = {
        (scene, item["unitKey"], part["name"])
        for scene, item in _units(manifest)
        for part in item["parts"]
    }
    expected = {
        ("Bathroom_downstairs", "Cabinet_B", "Cabinet_B_door_L"),
        ("Bathroom_downstairs", "Cabinet_B", "Cabinet_B_door_R"),
        ("Bathroom_upstairs", "Cabinet_C", "Cabinet_C_door"),
        ("Bathroom_upstairs", "Bathroom_cabinet", "Bathroom_cabinet_door"),
        ("Dining_room", "Cabinet_D", "Cabinet_D_door_L"),
        ("Dining_room", "Cabinet_D", "Cabinet_D_door_R"),
        ("TV_room", "Cabinet_D", "Cabinet_D_door_L"),
        ("TV_room", "Cabinet_D", "Cabinet_D_door_R"),
        ("Kitchen", "Fridge", "Fridge_door_freezer"),
        ("Kitchen", "Fridge", "Fridge_door_L"),
        ("Kitchen", "Fridge", "Fridge_door_R"),
    }
    missing = expected - attached
    assert not missing, "genuine parts lost by the adjacency guard: " + ", ".join(
        f"{s}/{u} <- {p}" for s, u, p in sorted(missing)
    )


def test_stove_no_longer_carries_the_hood(manifest):
    stoves = [
        (scene, item)
        for scene, item in _units(manifest)
        if item["unitKey"] == "Stove"
    ]
    assert stoves, "Stove disappeared from the Kitchen catalogue"
    for scene, item in stoves:
        names = [part["name"] for part in item["parts"]]
        assert "Stove_range_hood" not in names, f"{scene}/Stove still carries the hood"
        assert names == [], f"{scene}/Stove unexpectedly has parts: {names}"


def test_one_fixture_is_one_unit_and_lights_stay_separate(manifest):
    """One physical lamp is one row; unrelated lamps stay their own rows.

    The shells export a fixture as *sibling* nodes — a chandelier's body plus its
    five shades, a fan's base/blades/light kit, a track light's rail plus its
    three spots — and the builder used to give each piece a row of its own, so one
    ceiling lamp took six drags to move and three deletes to remove. The merge
    folds those pieces back into the row of the piece that reaches lowest (see
    `merge_fixture_members`); the rest become its `parts`.

    The counterexamples matter as much as the merges: two table lamps standing on
    the two nightstands are two rows, and four fluorescent tubes hanging in one
    hallway are four rows. Merging by name or by proximity instead of by contact
    would fuse those.
    """
    def units_named(scene, prefix):
        return [
            i for i in manifest[scene]["items"] if i["name"].startswith(prefix)
        ]

    # A chandelier: one row, its five shades as parts.
    chandeliers = units_named("Living_room", "Lamp_chandelier")
    assert len(chandeliers) == 1, [i["name"] for i in chandeliers]
    shades = sorted(p["name"] for p in chandeliers[0]["parts"])
    assert shades == [f"Lamp_chandelier_shade_{c}" for c in "ABCDE"], shades

    # A ceiling fan is a base + blades + light kit, and one row.
    fans = units_named("Bedroom_master", "CeilingFan_")
    assert len(fans) == 1, [i["name"] for i in fans]
    assert sorted(p["name"] for p in fans[0]["parts"]) == [
        "CeilingFan_Base",
        "CeilingFan_Blades",
    ]

    # A track light: rail plus three spots, one row.
    spots = units_named("Guest_room", "Lamp_spot_")
    assert len(spots) == 1, [i["name"] for i in spots]
    assert sorted(p["name"] for p in spots[0]["parts"]) == [
        "Lamp_ceiling_spot",
        "Lamp_spot_B",
        "Lamp_spot_C",
    ]

    # A wall lamp's body and shade are one row.
    wall = units_named("Hallway_upstairs", "Lamp_wall_shade")
    assert len(wall) == 6, [i["name"] for i in wall]
    for unit in wall:
        assert len(unit["parts"]) == 1, unit["name"]

    # Two table lamps, two rows: they stand apart, so nothing merges them.
    table = units_named("Bedroom_master", "Lamp_table_shade")
    assert len(table) == 2, [(i["name"], i["pos"]) for i in table]
    assert sorted(round(i["pos"][0], 3) for i in table) == [-1.693, 1.651]

    # Four fluorescent tubes in one hallway stay four fixtures.
    tubes = units_named("Hallway_upstairs", "Lamp_ceiling_fluorescent")
    assert len(tubes) == 4, [i["name"] for i in tubes]
    assert all(i["parts"] == [] for i in tubes)


def test_poses_are_the_primary_nodes_own_bottom_centre(manifest, generator):
    """A merged fixture's row must sit where the clients will look for it.

    Both clients rebuild a prop's frame from its *primary node's* geometry
    bottom-centre — `detachBakedProp` (`new THREE.Box3().setFromObject(unit)`) on
    the web, `TryMaterializeDemoFurniture` on the headset — and that same point
    is what the hit box, the selected outline and the rotate disc are placed on.
    So the row's `pos` has to be the bottom-centre of the node `nodePath` resolves
    to, in the scene's declared frame, and the merge must not have re-anchored a
    fixture to a piece that reaches higher: a ceiling ball lamp anchored to its
    ceiling rose would carry a pivot 0.227 m above the glass, leaving a selection
    box floating over the lamp and clicks landing on nothing.

    Checked with the GLB read directly rather than through the builder, so a
    generator bug cannot cancel itself out here.
    """
    models = _models_dir(generator)
    problems = []
    checked = 0
    for scene, entry in manifest.items():
        gltf = _read_glb_json(models / entry["file"])
        world, _parent, hidden = _glb_graph(gltf)
        origin = entry["shellOriginGlb"]
        for item in entry["items"]:
            idx = _resolve_scene_path(gltf, item["nodePath"])
            lo, hi = _node_aabb(gltf, idx, world, hidden)
            want = [
                round(-((lo[0] + hi[0]) * 0.5 - origin[0]), 4),
                round(lo[1] - origin[1], 4),
                round((lo[2] + hi[2]) * 0.5 - origin[2], 4),
            ]
            checked += 1
            if max(abs(want[k] - item["pos"][k]) for k in range(3)) > 1e-3:
                problems.append(
                    f"{scene}/{item['unitKey']} ({item['name']}): pos={item['pos']} "
                    f"but its node's bottom-centre is {want}"
                )
    assert checked > 1000, f"only {checked} rows checked"
    assert not problems, (
        "a row's pose is not its primary node's bottom-centre — the prop would "
        "drift or be selected by a box that is not around it:\n"
        + "\n".join(problems[:20])
    )


def test_no_fixture_was_left_in_pieces(manifest, generator):
    """The merge rule applied, measured on the GLBs themselves.

    Two mounted fixtures that share a parent and whose world boxes interpenetrate
    *are* one fixture (`merge_fixture_members`), so no two surviving fixture rows
    under one parent may overlap. This is the merge's own criterion, checked
    independently of the builder: if the pass stops running — a re-export that
    changes parentage, a lowered tolerance, a predicate that no longer matches —
    the pieces come back as separate rows and this fails.

    It is deliberately not "no two lamps anywhere overlap": two lamps can stand
    in different halves of a room under different parents, and they are still two
    things the user may move apart.
    """
    models = _models_dir(generator)
    problems = []
    fixtures = 0
    for scene, entry in manifest.items():
        gltf = _read_glb_json(models / entry["file"])
        world, parent, hidden = _glb_graph(gltf)
        boxes = {}
        for item in entry["items"]:
            if not generator.is_mounted_fixture(item["name"]):
                continue
            idx = _resolve_scene_path(gltf, item["nodePath"])
            boxes[item["unitKey"]] = (
                parent[idx],
                _node_aabb(gltf, idx, world, hidden),
                item["name"],
            )
        fixtures += len(boxes)
        for key, (par, box, name) in boxes.items():
            for other, (other_par, other_box, other_name) in boxes.items():
                if other <= key or par != other_par:
                    continue
                gap = _aabb_gap(box, other_box)
                if gap <= 1e-3:
                    problems.append(
                        f"{scene}: {name} ({key}) and {other_name} ({other}) are "
                        f"{gap:.4f} m apart yet still two rows"
                    )
    # The exact count is not the point; that the sweep found a roomful of lamps
    # to compare is. A predicate that stopped matching would pass an empty sweep.
    assert fixtures >= 60, f"only {fixtures} fixture rows found"
    assert not problems, (
        "mounted fixtures are still exported as several pieces:\n"
        + "\n".join(problems[:20])
    )


def test_only_mounted_fixtures_may_be_merged(generator):
    """The scope of the merge, which is what keeps it safe.

    Interpenetrating furniture siblings are the norm in these shells — a book on
    its shelf, a magazine on a table, a chair pushed under a desk, more than 375
    such pairs — so a general "siblings that touch are one thing" rule would fuse
    a bookcase into its books. Only a lamp (or chandelier, or ceiling fan) folds
    its pieces back in.
    """
    for name in (
        "Lamp_chandelier",
        "Lamp_chandelier_shade_A",
        "Lamp_wall_shade (12)",
        "Lamp_ceiling_ball",
        "CeilingFan_Base",
        "CeilingFan_Blades",
        "Fan_ceiling_LOD00",
        "CHANDELIER_crystal",
    ):
        assert generator.is_mounted_fixture(name), name

    for name in (
        "Book_L",
        "Shelf (1)",
        "Cabinet_lamp_holder",
        "OriginalLamps",  # a container, matched as a whole token, not a word
        "Bed_twin (1)",
        "Magazine_animals",
        "Table_side_A",
    ):
        assert not generator.is_mounted_fixture(name), name

    # And the classifier must agree with it, in both directions, or the pieces
    # would merge into a unit that `classify` would have refused to create.
    for name in ("Lamp_wall_shade", "CeilingFan_Lamps", "Chandelier_A"):
        assert generator.classify(name) == "furniture", name


def test_fixture_groups_join_by_contact_and_close_transitively(generator):
    """The grouping rule, on synthetic boxes.

    Contact is transitive, not per-piece against an anchor: a fan's blades touch
    the hub but sit 4.4 cm above the light kit, and a track light's end spots are
    28 cm apart with the rail between them. Anchoring each piece against one
    reference would leave those two behind.
    """
    def unit(index, name):
        return {"nodeIndex": index, "name": name, "parts": []}

    def box(lo, hi):
        return [list(lo), list(hi)]

    hub, blades, kit = unit(0, "CeilingFan_Base"), unit(1, "CeilingFan_Blades"), unit(2, "CeilingFan_Lamps")
    boxes = {
        0: box((0, 0.0, 0), (1, 1.0, 1)),      # the hub
        1: box((0, 1.0, 0), (1, 2.0, 1)),      # the blades, touching the hub
        2: box((0, 2.0, 0), (1, 3.0, 1)),      # the light kit, touching the blades
    }
    # The kit is a metre above the hub, so a pass that only tests each piece
    # against one reference (the lowest, the first, the biggest) leaves it out.
    # Following the contact chain instead puts all three together.
    groups = generator.fixture_groups([hub, blades, kit], boxes)
    assert len(groups) == 1, [[u["name"] for u in g] for g in groups]
    assert sorted(u["name"] for u in groups[0]) == [
        "CeilingFan_Base",
        "CeilingFan_Blades",
        "CeilingFan_Lamps",
    ]

    # Two lamps 4 cm apart are two lamps: the tolerance only absorbs float noise.
    near_a, near_b = unit(0, "Lamp_wall_shade"), unit(1, "Lamp_wall_shade")
    apart = {0: box((0, 0, 0), (1, 1, 1)), 1: box((0, 1.04, 0), (1, 2, 1))}
    assert len(generator.fixture_groups([near_a, near_b], apart)) == 2

    # Touching exactly, or within the float-noise tolerance, is a merge.
    for gap in (0.0, 0.0005, -0.5):
        touching = {0: box((0, 0, 0), (1, 1, 1)), 1: box((0, 1.0 + gap, 0), (1, 2, 1))}
        assert len(generator.fixture_groups([near_a, near_b], touching)) == 1, gap

    # Overlapping on two axes but clear on the third is not contact: boxes have
    # to touch on every axis, the same rule the structural parts use.
    sideways = {0: box((0, 0, 0), (1, 1, 1)), 1: box((0, 0.5, 1.05), (1, 1.5, 2))}
    assert len(generator.fixture_groups([near_a, near_b], sideways)) == 2


def test_fixture_anchor_is_the_lowest_piece(generator):
    """`pos` must stay the prop's visual bottom, so the lowest piece keeps the row.

    The row's pose also places the hit box, the outline and the rotate disc, and
    the piece that keeps the row must be one that already had a row: the seeder
    never rewrites positions (`seed_demo_furniture`), so re-anchoring a fixture to
    a piece with no row would leave the surviving row at the old pose and drift
    the fixture. Ties keep the earlier node so the choice cannot flip between
    runs.
    """
    def unit(index, name, bottom):
        return {"nodeIndex": index, "name": name, "bottom": bottom}

    pieces = [unit(7, "Lamp_ceiling_ball", 2.613), unit(9, "Lamp_ceiling_ball_glass", 2.386)]
    boxes = {7: [[-1, 2.613, -1], [1, 2.7, 1]], 9: [[-1, 2.386, -1], [1, 2.62, 1]]}
    assert generator.fixture_anchor(pieces, boxes)["nodeIndex"] == 9

    # A tie goes to the earlier node.
    same = {7: [[-1, 2.386, -1], [1, 2.7, 1]], 9: [[-1, 2.386, -1], [1, 2.62, 1]]}
    assert generator.fixture_anchor(pieces, same)["nodeIndex"] == 7


def test_node_paths_are_unique_within_each_scene(manifest):
    for scene, data in manifest.items():
        paths = [i["nodePath"] for i in data["items"]]
        assert len(paths) == len(set(paths)), f"{scene} has duplicate node paths"


def test_object_ids_are_unique_within_each_scene(manifest):
    for scene, data in manifest.items():
        ids = [i["objectId"] for i in data["items"]]
        assert len(ids) == len(set(ids)), f"{scene} has duplicate object ids"


# ------------------------------------------------------------------------
# Freshness / client-contract guards
#
# The cases above only check the JSON against itself. The ones below close the
# real hole: the manifest is generated offline and shipped next to the GLB it
# describes. If a GLB is re-exported (node count/order change) without
# rebuilding the manifest, every committed `nodePath` still parses as valid
# JSON-relative data but no longer resolves to the same node in the new graph,
# so hiding, dragging and deleting all fail silently in the UI. These tests pin
# the committed JSON to the committed GLBs and to the clients' lookup contract.
# ------------------------------------------------------------------------


def test_mounted_lamps_are_furniture_not_structure(generator):
    """A lamp's mounting surface must not reclassify it as structure.

    "Lamp_ceiling_spot" and "Lamp_wall_shade" name the surface they hang on, and
    the structural list matches substrings — so before the mounted-furniture rule
    every ceiling and wall lamp of every room came out structural: drawn as
    scenery, with no furniture row, and therefore invisible to selection and
    drag on both clients while "Lamp_spot_A" stayed editable.
    """
    for name in (
        "Lamp_ceiling_spot",
        "Lamp_ceiling_circle (5)",
        "Lamp_wall_shade (12)",
        "Lamp_cellar_wall",
        "Lamp_bathroom_wall",
        "Lamp_ceiling_fluorescent",
        "CeilingFan_Blades",
        "CeilingFan_Lamps",
    ):
        assert generator.classify(name) == "furniture", name

    # The rule must not have swallowed the fittings that really are structure.
    # ("OriginalLamps" is not this rule's business: it does classify as furniture
    # by its "lamp" substring, which is why `is_container` is consulted first —
    # see test_container_nodes_are_never_units.)
    for name in (
        "Ceiling_Ceiling_6x6",
        "Wall_WallIn_A_3x",
        "Wall_Stairs_main_steps",
        "Floor_Floor_6x3_stairs_L",
        "Bathroom_sink_double",
        "Door_A_L",
    ):
        assert generator.classify(name) == "structural", name


@pytest.fixture(scope="module")
def generator():
    """Load `scripts/build_demo_furniture_manifest.py` without running it.

    The script sits outside any package, so it is imported by path. It is
    guarded by `if __name__ == "__main__"`, so importing has no side effects
    (nothing is written to disk).
    """
    assert GENERATOR.exists(), f"generator missing: {GENERATOR}"
    spec = importlib.util.spec_from_file_location(
        "build_demo_furniture_manifest", GENERATOR
    )
    assert spec and spec.loader, f"cannot load generator: {GENERATOR}"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _models_dir(generator) -> Path:
    """Return the GLB directory or skip (defends against a shallow clone)."""
    models = generator.MODELS_DIR
    if not models.exists():
        pytest.skip(f"model assets missing (shallow clone?): {models}")
    return models


@pytest.fixture(scope="module")
def scene_builds(generator):
    """Rebuild every scene once and cache it: 22 GLB parses are expensive."""
    models = _models_dir(generator)
    results = {}
    for path in sorted(models.glob("*.glb")):
        results[path.stem] = generator.build(path, path.stem)
    return results


def _items_difference(scene: str, fresh: list, disk: list) -> str:
    """Pinpoint the first differing item field between a rebuild and the JSON."""
    if len(fresh) != len(disk):
        return f"{scene}.items: count manifest={len(disk)} rebuild={len(fresh)}"
    for i, (a, b) in enumerate(zip(fresh, disk)):
        if a == b:
            continue
        keys = list(a) + [k for k in b if k not in a]
        for key in keys:
            if a.get(key) != b.get(key):
                return (
                    f"{scene}.items[{i}] ({a.get('unitKey')}).{key}: "
                    f"manifest={b.get(key)!r} rebuild={a.get(key)!r}"
                )
        return f"{scene}.items[{i}] differ"
    return f"{scene}.items: differ"


def test_manifest_covers_every_glb(manifest, generator):
    """The catalogue and the shipped GLBs must describe the same set of rooms."""
    models = _models_dir(generator)
    glb_scenes = {p.stem for p in models.glob("*.glb")}
    manifest_scenes = set(manifest)

    missing = sorted(glb_scenes - manifest_scenes)
    stale = sorted(manifest_scenes - glb_scenes)
    assert not missing, f"GLBs missing from the manifest: {', '.join(missing)}"
    assert not stale, (
        f"manifest entries without a GLB (deleted/renamed asset): {', '.join(stale)}"
    )

    for scene, entry in manifest.items():
        assert entry["file"] == f"{scene}.glb", (
            f"{scene}: file is {entry['file']!r}, expected {scene}.glb"
        )


def test_manifest_matches_glb_rebuild(manifest, scene_builds):
    """The committed manifest must equal a fresh rebuild of the committed GLBs.

    This is the freshness guard: its typical trigger is "re-exported a GLB but
    forgot to regenerate the manifest". Both sides run the same code on the same
    files, so values are compared with exact equality (the JSON round-trip of
    `round(v, 4)` / `round(v, 5)` is bit-stable). Failure output names the exact
    scene and field so the fix (re-run the generator) is obvious.
    """
    problems = []
    for scene, entry in manifest.items():
        if scene not in scene_builds:
            problems.append(f"{scene}: no GLB to rebuild from")
            continue
        units, _report, _node_count, origin, size = scene_builds[scene]
        expected_origin = [round(v, 4) for v in origin]
        expected_size = [round(v, 4) for v in size]

        if entry["items"] != units:
            problems.append(_items_difference(scene, units, entry["items"]))
        if entry["shellOriginGlb"] != expected_origin:
            problems.append(
                f"{scene}.shellOriginGlb: manifest={entry['shellOriginGlb']} "
                f"rebuild={expected_origin}"
            )
        if entry["shellSizeGlb"] != expected_size:
            problems.append(
                f"{scene}.shellSizeGlb: manifest={entry['shellSizeGlb']} "
                f"rebuild={expected_size}"
            )

    assert not problems, (
        "committed manifest is stale versus a fresh rebuild of the GLBs "
        "(re-run scripts/build_demo_furniture_manifest.py):\n" + "\n".join(problems)
    )


def _read_glb_json(path: Path) -> dict:
    """Parse the JSON chunk out of a binary glTF, independently of the builder.

    Deliberately re-implemented here (rather than importing the generator) so
    the resolution test below proves the *contract*, not that the builder agrees
    with itself.
    """
    data = path.read_bytes()
    assert data[:4] == b"glTF", f"{path.name} is not a binary glTF"
    json_len = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20:20 + json_len])


def _resolve_scene_path(gltf: dict, node_path: str) -> int:
    """Walk a child-index path exactly as three.js/glTFast do on the clients.

    `path[0]` indexes the scene's root node list; each following step indexes
    the `children` array of the node reached so far. Raises on any index that
    runs off the graph so the caller can report scene/unit/path detail.
    """
    steps = node_path.split(".")
    scene_idx = gltf.get("scene", 0)
    roots = gltf["scenes"][scene_idx]["nodes"]
    first = int(steps[0])
    if first >= len(roots):
        raise IndexError(f"root index {first} out of range ({len(roots)} roots)")
    idx = roots[first]
    for depth, raw in enumerate(steps[1:], start=1):
        children = gltf["nodes"][idx].get("children")
        if not children:
            raise LookupError(f"node {idx} has no children (step {depth})")
        step = int(raw)
        if step >= len(children):
            raise IndexError(
                f"child {step} out of range at node {idx} ({len(children)} children)"
            )
        idx = children[step]
    return idx


LOD_SUFFIX = re.compile(r"_LOD0*(\d+)$", re.IGNORECASE)


def _glb_graph(gltf: dict):
    """World matrices, parents and LOD hiding for every node of a GLB.

    `hidden` mirrors what both clients do with the shell: a node whose name ends
    in `_LOD<nn>` beyond the first is not drawn, so its geometry is not the
    prop's box. Reading this off the GLB rather than the generator is what makes
    the pose test below an independent check.
    """
    world: dict = {}
    parent: dict = {}
    hidden: dict = {}

    def walk(index: int, matrix: list, inherited: bool, parent_index) -> None:
        node = gltf["nodes"][index]
        own = _mat_mul(matrix, _local_matrix(node))
        world[index] = own
        parent[index] = parent_index
        match = LOD_SUFFIX.search(node.get("name") or "")
        hidden[index] = inherited or bool(match and int(match.group(1)) > 0)
        for child in node.get("children", []):
            walk(child, own, hidden[index], index)

    for root in gltf["scenes"][gltf.get("scene", 0)]["nodes"]:
        walk(root, _mat_identity(), False, None)
    return world, parent, hidden


def _node_aabb(gltf: dict, index: int, world: dict, hidden: dict):
    """World-space AABB of the visible geometry under a node.

    From the accessors' own `min`/`max` rather than a vertex sweep: the shells
    include exports whose vertices are already world-space with an identity node
    matrix, and the box is what the clients compute on load either way.
    """
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    stack = [index]
    while stack:
        cur = stack.pop()
        if hidden[cur]:
            continue
        node = gltf["nodes"][cur]
        matrix = world[cur]
        mesh = node.get("mesh")
        if mesh is not None:
            for prim in gltf["meshes"][mesh].get("primitives", []):
                accessor = gltf["accessors"][prim["attributes"]["POSITION"]]
                amin, amax = accessor.get("min"), accessor.get("max")
                if not amin or not amax:
                    continue
                for corner in range(8):
                    p = [
                        amin[0] if (corner & 1) == 0 else amax[0],
                        amin[1] if (corner & 2) == 0 else amax[1],
                        amin[2] if (corner & 4) == 0 else amax[2],
                    ]
                    w = [
                        matrix[0] * p[0] + matrix[4] * p[1] + matrix[8] * p[2] + matrix[12],
                        matrix[1] * p[0] + matrix[5] * p[1] + matrix[9] * p[2] + matrix[13],
                        matrix[2] * p[0] + matrix[6] * p[1] + matrix[10] * p[2] + matrix[14],
                    ]
                    for k in range(3):
                        lo[k] = min(lo[k], w[k])
                        hi[k] = max(hi[k], w[k])
        stack.extend(node.get("children", []))
    return lo, hi


def _aabb_gap(a, b) -> float:
    """Largest per-axis separation of two world AABBs; 0 when they overlap."""
    return max(
        0.0,
        max([a[0][k] - b[1][k] for k in range(3)] + [b[0][k] - a[1][k] for k in range(3)]),
    )


def test_node_paths_resolve_in_glb(manifest, generator):
    """Every committed nodePath must resolve to the same node in the real GLB.

    Independent of the generator: this reads the GLB itself and re-implements
    the client lookup, so it validates the deployed contract (hide/drag/delete
    all depend on it) rather than re-checking generator self-consistency.
    """
    models = _models_dir(generator)
    failures = []
    for scene, entry in manifest.items():
        glb = models / entry["file"]
        if not glb.exists():
            failures.append(f"{scene}: missing GLB {glb.name}")
            continue
        gltf = _read_glb_json(glb)
        for item in entry["items"]:
            targets = [(item["nodePath"], item["name"], item["nodeIndex"])]
            targets += [
                (p["nodePath"], p["name"], p["nodeIndex"]) for p in item["parts"]
            ]
            for node_path, name, node_index in targets:
                where = f"{scene}/{item['unitKey']} path {node_path!r}"
                try:
                    resolved = _resolve_scene_path(gltf, node_path)
                except (IndexError, KeyError, ValueError, LookupError) as exc:
                    failures.append(f"{where}: {type(exc).__name__}: {exc}")
                    continue
                node = gltf["nodes"][resolved]
                if node.get("name") != name:
                    failures.append(
                        f"{where}: name manifest={name!r} glb={node.get('name')!r}"
                    )
                if resolved != node_index:
                    failures.append(
                        f"{where}: nodeIndex manifest={node_index} glb={resolved}"
                    )

    assert not failures, (
        "manifest node paths no longer resolve to their nodes in the shipped "
        "GLBs:\n" + "\n".join(failures[:30])
    )


def test_locator_encoding(manifest):
    """The client locator strings must be derivable from scene/unit/nodePath.

    `prefab` is the only string besides `object_id` that reaches the clients, so
    its exact shape ("demopart:<scene>:<nodePath>") is part of the wire contract.
    """
    for scene, entry in manifest.items():
        for item in entry["items"]:
            assert item["prefab"] == f"demopart:{scene}:{item['nodePath']}", (
                f"{scene}/{item['unitKey']}: prefab {item['prefab']!r} "
                f"!= demopart:{scene}:{item['nodePath']}"
            )
            assert item["objectId"] == f"demo:{scene}:{item['unitKey']}", (
                f"{scene}/{item['unitKey']}: objectId {item['objectId']!r} "
                f"!= demo:{scene}:{item['unitKey']}"
            )
            for part in item["parts"]:
                assert part["prefab"] == f"demopart:{scene}:{part['nodePath']}", (
                    f"{scene}/{item['unitKey']} part {part['name']}: prefab "
                    f"{part['prefab']!r} != demopart:{scene}:{part['nodePath']}"
                )


# ------------------------------------------------------------------------
# Room-origin contract
#
# A pose is room-local, so it is only correct relative to the point the clients
# re-centre the shell on. Both clients prefer the exported
# `__RoomFrameMin`/`__RoomFrameMax` pair over the geometry bounds
# (`inspectRoomModel` in planner/src/scene/roomModel.ts, and Unity's read-only
# room preparation), and the frame's floor is the walking surface while the
# geometry AABB bottom is the floor slab's *underside*. Measuring poses from the
# AABB therefore lifted every preset prop of a formal room by the slab thickness
# — invisible in `#/demo`, where the props are still baked into the shell, and
# half a metre of daylight in a room created from the lobby, where each row is
# materialised at its catalogue pose.
# ------------------------------------------------------------------------

FRAME_MIN_NAME = "__RoomFrameMin"
FRAME_MAX_NAME = "__RoomFrameMax"

# A prop whose baked geometry touches the floor must be posed there. The margin
# only has to absorb float noise: the bug this guards was 0.5 m.
FLOOR_TOLERANCE_M = 0.02
FLOOR_STANDING_UNITS = [
    ("Bedroom_girl", "Bed_twin_LOD00"),
    ("Kitchen", "Fridge"),
    ("Living_room", "Sofa_3seat"),
    ("Office", "Workdesk"),
    ("TV_room", "Side_table_D"),
    ("Bathroom_downstairs", "Carpet_C (1)"),
]

# Floor a scene count below which the origin test below would check nothing.
MIN_FRAMED_SCENES = 10


def _mat_identity():
    return [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]


def _mat_mul(a, b):
    out = [0.0] * 16
    for c in range(4):
        for r in range(4):
            out[c * 4 + r] = sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4))
    return out


def _local_matrix(node: dict) -> list:
    """A node's local transform, column-major as glTF stores it."""
    if "matrix" in node:
        return [float(v) for v in node["matrix"]]
    tx, ty, tz = (float(v) for v in node.get("translation", [0, 0, 0]))
    x, y, z, w = (float(v) for v in node.get("rotation", [0, 0, 0, 1]))
    sx, sy, sz = (float(v) for v in node.get("scale", [1, 1, 1]))
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    return [
        (1 - 2 * (yy + zz)) * sx, (2 * (xy + wz)) * sx, (2 * (xz - wy)) * sx, 0,
        (2 * (xy - wz)) * sy, (1 - 2 * (xx + zz)) * sy, (2 * (yz + wx)) * sy, 0,
        (2 * (xz + wy)) * sz, (2 * (yz - wx)) * sz, (1 - 2 * (xx + yy)) * sz, 0,
        tx, ty, tz, 1,
    ]


def _node_world_matrix(gltf: dict, name: str):
    """World matrix of the first node called `name`, walked as the clients walk.

    Re-implemented here instead of taken from the generator so that the origin
    test below proves the contract against the GLB, not that the builder agrees
    with itself.
    """
    found = []

    def walk(index: int, parent: list) -> None:
        node = gltf["nodes"][index]
        matrix = _mat_mul(parent, _local_matrix(node))
        if node.get("name") == name:
            found.append(matrix)
        for child in node.get("children", []):
            walk(child, matrix)

    for root in gltf["scenes"][gltf.get("scene", 0)]["nodes"]:
        walk(root, _mat_identity())
    return found[0] if found else None


def _frame_origin(gltf: dict):
    """The clients' room origin: the frame's centre in x/z, its floor in y."""
    bottom = _node_world_matrix(gltf, FRAME_MIN_NAME)
    top = _node_world_matrix(gltf, FRAME_MAX_NAME)
    if bottom is None or top is None:
        return None
    # `inspectRoomModel` builds a Box3 from the two points, then takes that
    # box's centre for x/z and its minimum for y.
    low_x, high_x = sorted((bottom[12], top[12]))
    low_y, _high_y = sorted((bottom[13], top[13]))
    low_z, high_z = sorted((bottom[14], top[14]))
    return [
        round((low_x + high_x) * 0.5, 4),
        round(low_y, 4),
        round((low_z + high_z) * 0.5, 4),
    ]


def test_poses_are_relative_to_the_client_room_origin(manifest, generator):
    """`shellOriginGlb` must be the point the clients re-centre the shell on.

    It is also the anchor every `items[].pos` is relative to, so when it drifts
    from the clients' rule the whole catalogue of a room is displaced — the
    half-metre lift this guards against was only visible in lobby-created rooms,
    because `#/demo` renders the props baked into the shell instead.
    """
    models = _models_dir(generator)
    framed = 0
    problems = []
    for scene, entry in manifest.items():
        gltf = _read_glb_json(models / entry["file"])
        expected = _frame_origin(gltf)
        if expected is None:
            continue
        framed += 1
        if entry["shellOriginGlb"] != expected:
            problems.append(
                f"{scene}.shellOriginGlb: manifest={entry['shellOriginGlb']} "
                f"frame={expected}"
            )

    assert framed >= MIN_FRAMED_SCENES, (
        f"only {framed} scenes expose a {FRAME_MIN_NAME}/{FRAME_MAX_NAME} pair; "
        "the room-origin contract is no longer being exercised"
    )
    assert not problems, (
        "catalogue poses are not relative to the clients' room origin "
        "(re-run scripts/build_demo_furniture_manifest.py):\n" + "\n".join(problems)
    )


def test_floor_standing_props_sit_on_the_floor(manifest):
    """Furniture that touches the floor must be posed on it, not above it.

    This is the user-visible half of the origin contract: the shell the clients
    draw has its floor at y=0, so a prop standing on that floor belongs at y≈0.
    The pre-fix catalogue posed each of these at y≈0.5.
    """
    poses = {
        (scene, item["unitKey"]): item["pos"][1]
        for scene, data in manifest.items()
        for item in data["items"]
    }
    problems = []
    for scene, key in FLOOR_STANDING_UNITS:
        assert (scene, key) in poses, f"{scene}/{key} disappeared from the catalogue"
        y = poses[(scene, key)]
        if abs(y) > FLOOR_TOLERANCE_M:
            problems.append(
                f"{scene}/{key}: pos.y={y} (expected |y| <= {FLOOR_TOLERANCE_M})"
            )
    assert not problems, (
        "floor-standing props are not on the floor — the catalogue origin is "
        "probably back on the geometry AABB instead of the room frame:\n"
        + "\n".join(problems)
    )
