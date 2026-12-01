"""Office interaction ownership. Stable locators preserve the source assets.

Small props travel with their supporting furniture, not as 105 independent
network objects. Unlisted props (wall shelves, ceiling lights, rug) stay baked.
The raw extraction manifest remains untouched and is the rollback source.
"""
from copy import deepcopy


GROUPS = {
    30: list(range(17, 30)) + [31, 32, 33],
    # The two boxes on the FLOOR under the desk are not desk accessories.
    # Book 72 rests on top of the desktop PC, not on the extension shelf.
    35: list(range(51, 63)) + [69, 70, 71, 73, 74, 75, 76] + list(range(78, 83))
        + [84, 85, 86, 90, 91, 93, 111],
    44: [45, 46, 66],
    48: [41, 64],
    67: [68],
    94: [34, 39, 40, 47, 65, 72, 77, 83, 87, 88, 89, 101, 102, 103, 115],
    104: [],
    108: [112, 113, 114],
}


def grouped_office_units(items: list[dict]) -> list[dict]:
    by_path = {item["nodePath"]: item for item in items}
    groups = []
    for root, children in GROUPS.items():
        unit = deepcopy(by_path[f"0.1.{root}"])
        paths = [f"0.1.{i}" for i in children]
        if root == 94:
            paths.append("0.2.4")  # Desk task lamp, not the ceiling fixtures.
        for path in paths:
            child = deepcopy(by_path[path])
            unit.setdefault("parts", []).extend(child.pop("parts", []))
            unit["parts"].append(child)
        # These nodes were classified as structural by the generic extractor.
        # They are drawers/doors, not part of the room shell.
        for index in {35: range(36, 39), 94: range(95, 101), 108: range(109, 111)}.get(root, []):
            path = f"0.1.{index}"
            unit.setdefault("parts", []).append({
                "nodePath": path, "prefab": f"demopart:Office:{path}",
                "name": "Attached drawer/door",
            })
        groups.append(unit)
    return groups


def retired_office_locator(prefab: str) -> bool:
    """Old layouts cannot reintroduce a grouped child as an independent row."""
    return prefab.startswith("demopart:Office:") and prefab not in {
        f"demopart:Office:0.1.{root}" for root in GROUPS
    }


async def upgrade_office_room(session, room, scene) -> bool:
    """Idempotent, transactional upgrade; original rows archived as a layout.

    Keep surviving root positions/ids and user-added catalogue objects. Never
    reseed an initialized room (a deleted group must stay deleted). Serialize
    callers using the room row lock before calling this function.
    """
    import uuid
    from sqlalchemy import select
    from app.models.layout import Layout
    from app.models.vr_furniture import VrFurniture
    from app.services.demo_furniture import demo_id_for_scene, seed_demo_furniture
    from app.websocket.protocol import nested_furniture

    if demo_id_for_scene(scene) != "Office":
        return False
    rows = (await session.execute(select(VrFurniture).where(
        VrFurniture.room_id == room.id))).scalars().all()
    obsolete = [row for row in rows if retired_office_locator(row.prefab_name)]
    if obsolete:
        session.add(Layout(
            id=str(uuid.uuid4()), room_id=room.id,
            name="Office 交互分组前自动备份", created_by=room.created_by or "system",
            description="原始独立物件状态留档；加载时将按新版桌柜分组，备份数据不改写。",
            furniture_data=[nested_furniture(row) for row in rows],
        ))
        for row in obsolete:
            await session.delete(row)
    if not room.demo_furniture_initialized:
        await session.flush()
        await seed_demo_furniture(session, room_id=room.id, scene=scene,
                                  created_by=room.created_by)
        room.demo_furniture_initialized = True
        return True
    return bool(obsolete)
