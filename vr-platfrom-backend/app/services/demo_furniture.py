"""Bundled demo rooms ship their props baked into the room shell.

This module turns those baked props into ordinary `vr_furniture` rows when a
room is created from a system demo scene, so both clients can select, move,
rotate and delete them with the collaboration protocol they already use.

The catalogue in `data/demo_furniture_manifest.json` is generated offline by
`scripts/build_demo_furniture_manifest.py`; module boundaries and poses are
derived from the GLB geometry, never from the loaders, which keeps the ids
rebuildable on both clients.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.room import Room
from app.models.scene import Scene
from app.models.vr_furniture import VrFurniture

class DemoCatalogueError(RuntimeError):
    """The bundled demo-furniture catalogue is missing, unreadable or malformed.

    Raised in preference to falling back to an empty catalogue. An empty
    catalogue is indistinguishable from "this build ships no demo rooms", so
    the fallback used to turn a broken deployment into rooms that quietly lost
    every editable prop, instead of into something an operator could act on.
    """


MANIFEST_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "demo_furniture_manifest.json"
)

ID_PREFIX = "demo"
PREFAB_PREFIX = "demopart:"

_REBUILD_HINT = "run scripts/build_demo_furniture_manifest.py to rebuild it"


@lru_cache(maxsize=1)
def _catalogue() -> dict:
    """The whole manifest as `{sceneId: entry}`, read once per process.

    Every failure mode raises `DemoCatalogueError` carrying the path and the
    rebuild hint; there is deliberately no empty-catalogue fallback. Callers
    that must survive a broken deployment have to say so explicitly —
    `app.api.room` does, because the room itself is already committed by then.
    """
    try:
        raw = MANIFEST_PATH.read_text(encoding="utf-8")
    except OSError as exc:
        raise DemoCatalogueError(
            f"demo furniture catalogue unreadable: {MANIFEST_PATH} ({exc}); "
            f"{_REBUILD_HINT}"
        ) from exc
    try:
        catalogue = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise DemoCatalogueError(
            f"demo furniture catalogue is not valid JSON: {MANIFEST_PATH} "
            f"(line {exc.lineno}, column {exc.colno}: {exc.msg}); {_REBUILD_HINT}"
        ) from exc
    if not isinstance(catalogue, dict):
        raise DemoCatalogueError(
            f"demo furniture catalogue must map scene ids to entries, got "
            f"{type(catalogue).__name__}: {MANIFEST_PATH}"
        )
    for scene_id, entry in catalogue.items():
        if not isinstance(entry, dict):
            raise DemoCatalogueError(
                f"demo furniture catalogue scene {scene_id!r} must be an object, "
                f"got {type(entry).__name__}: {MANIFEST_PATH}"
            )
        items = entry.get("items")
        if items is not None and not isinstance(items, list):
            raise DemoCatalogueError(
                f"demo furniture catalogue scene {scene_id!r} has a non-list "
                f"`items` ({type(items).__name__}): {MANIFEST_PATH}"
            )
    return catalogue


def reload_catalogue() -> dict:
    """Drop the memoised catalogue and read it again from disk.

    The manifest is a build artefact that an upgrade replaces in place, and
    `_catalogue` memoises it, so without this a new file would stay invisible
    for the lifetime of the process. Raises the same `DemoCatalogueError` as
    `_catalogue`, so a reload of a broken file fails loudly rather than quietly
    swapping in an empty catalogue.
    """
    _catalogue.cache_clear()
    return _catalogue()


def catalogue_summary(catalogue: dict) -> dict:
    """Headline counts of a catalogue, for the reload endpoint and for logs."""
    return {
        "scenes": len(catalogue),
        "units": sum(len(entry.get("items") or []) for entry in catalogue.values()),
        "sceneIds": sorted(catalogue),
    }


def demo_id_for_scene(scene: Scene | None) -> str | None:
    """Demo id for a system scene, or None for uploaded scenes."""
    if scene is None:
        return None
    metadata = scene.metadata_ or {}
    demo_id = metadata.get("demoId")
    return demo_id if isinstance(demo_id, str) and demo_id else None


def demo_units(demo_id: str | None) -> list[dict]:
    if not demo_id:
        return []
    entry = _catalogue().get(demo_id)
    items = list(entry.get("items", [])) if entry else []
    if demo_id == "Office" and items:
        from app.services.office_interactions import grouped_office_units
        return grouped_office_units(items)
    return items


def object_id(room_id: str, unit_key: str) -> str:
    """Room-scoped id: several rooms may be created from the same demo scene,
    and `vr_furniture.object_id` is globally unique."""
    return f"{ID_PREFIX}:{room_id}:{unit_key}"


def parse_object_id(object_id_value: str) -> str | None:
    """Unit key of a demo furniture id, or None for regular catalogue prefabs."""
    prefix = f"{ID_PREFIX}:"
    if not object_id_value.startswith(prefix):
        return None
    remainder = object_id_value[len(prefix) :]
    _, separator, unit_key = remainder.partition(":")
    return unit_key if separator and unit_key else None


def node_locator(scene_id: str, unit: dict) -> str:
    """`prefab_name` for a baked prop.

    The clients only ever receive `objectId` and `prefab`, so the shell node
    they must detach travels in `prefab_name` as "demopart:<scene>:<path>",
    where <path> is the child-index chain from the glTF scene root.
    """
    locator = unit.get("prefab")
    if isinstance(locator, str) and locator:
        return locator
    return f"{PREFAB_PREFIX}{scene_id}:{unit.get('nodePath', '')}"


def is_demo_locator(prefab_name: str | None) -> bool:
    return bool(prefab_name) and prefab_name.startswith(PREFAB_PREFIX)


def shell_payload(demo_id: str | None) -> dict | None:
    """`{"sceneId", "locators", "parts"}` for a demo scene, else None.

    `locators` is the *whole* baked set, not just the ids still present as rows:
    the shell GLB is immutable, so a prop somebody deleted would otherwise come
    back for the next user who joins.

    `parts` maps a prop's locator to the locators of nodes the exporter placed
    *beside* it rather than under it (Bathroom_downstairs keeps its cabinet doors
    next to the cabinet). Clients cannot infer that from names — `Workdesk` and
    `Workdesk_extension` are separate props — so it travels as data.
    """
    units = [u for u in demo_units(demo_id) if u.get("unitKey")]
    if not demo_id or not units:
        return None

    locators: list[str] = []
    parts: dict[str, list[str]] = {}
    for unit in units:
        locator = node_locator(demo_id, unit)
        locators.append(locator)
        owned = [node_locator(demo_id, part) for part in unit.get("parts", [])]
        if owned:
            parts[locator] = owned
            locators.extend(owned)

    unique = list(dict.fromkeys(locators))
    return {"sceneId": demo_id, "locators": unique, "parts": parts}


async def demo_shell_payload(
    session: AsyncSession, room_id: str
) -> dict | None:
    """Only split baked props in rooms that completed the seed migration.

    Older rooms have no demo furniture rows. Sending a shell hide-list for
    them would erase all of their original furniture on every client.
    """
    result = await session.execute(
        select(Room, Scene)
        .join(Scene, Room.scene_id == Scene.id)
        .where(Room.id == room_id)
    )
    row = result.one_or_none()
    if row is None or not row[0].demo_furniture_initialized:
        return None
    return shell_payload(demo_id_for_scene(row[1]))


async def seed_demo_furniture(
    session: AsyncSession,
    *,
    room_id: str,
    scene: Scene | None,
    created_by: str | None,
) -> int:
    """Publish the demo room's props as editable furniture rows.

    Idempotent and self-healing. Rows the user created are never touched; the
    rows this seeder owns are reconciled against the catalogue:

    * a unit the catalogue no longer lists is dropped, because its locator can
      no longer be resolved against the shell and the row could only ever be a
      ghost the clients silently skip;
    * a surviving unit whose locator moved — the catalogue is regenerated
      offline whenever the GLB layout changes — gets the new locator, that
      value being derived from the shell geometry rather than from anything
      the user edited;
    * everything else, position included, is left alone, so a room that has
      been arranged by hand keeps its layout and a re-run only fills gaps.
    """
    demo_id = demo_id_for_scene(scene)
    units = demo_units(demo_id)
    if not units or not demo_id:
        return 0

    catalogue = {unit["unitKey"]: unit for unit in units if unit.get("unitKey")}

    rows = (
        (
            await session.execute(
                select(VrFurniture).where(VrFurniture.room_id == room_id)
            )
        )
        .scalars()
        .all()
    )

    known: set[str] = set()
    for row in rows:
        unit_key = parse_object_id(row.object_id)
        if unit_key is None:
            # A catalogue prefab the user placed; not ours to prune.
            known.add(row.object_id)
            continue
        unit = catalogue.get(unit_key)
        if unit is None:
            await session.delete(row)
            continue
        locator = node_locator(demo_id, unit)
        if row.prefab_name != locator:
            row.prefab_name = locator
        known.add(row.object_id)

    added = 0
    for unit in units:
        unit_key = unit.get("unitKey")
        if not unit_key:
            continue
        identifier = object_id(room_id, unit_key)
        if identifier in known:
            continue
        pos = unit.get("pos") or [0, 0, 0]
        rot = unit.get("rot") or [0, 0, 0, 1]
        scale = unit.get("scale") or [1, 1, 1]
        session.add(
            VrFurniture(
                object_id=identifier,
                room_id=room_id,
                created_by=created_by,
                prefab_name=node_locator(demo_id, unit),
                pos_x=float(pos[0]),
                pos_y=float(pos[1]),
                pos_z=float(pos[2]),
                rot_x=float(rot[0]),
                rot_y=float(rot[1]),
                rot_z=float(rot[2]),
                rot_w=float(rot[3]),
                scale_x=float(scale[0]),
                scale_y=float(scale[1]),
                scale_z=float(scale[2]),
                extra_data=json.dumps(
                    {
                        "demo": True,
                        "sceneId": demo_id,
                        "name": unit.get("name"),
                        "category": unit.get("category"),
                        "nodePath": unit.get("nodePath"),
                        "parts": [
                            {"name": p.get("name"), "path": p.get("nodePath")}
                            for p in unit.get("parts", [])
                        ],
                    },
                    ensure_ascii=False,
                ),
                version=1,
            )
        )
        known.add(identifier)
        added += 1
    return added
