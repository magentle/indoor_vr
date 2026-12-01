"""Atomic replacement of the server-authoritative furniture in a room."""
from __future__ import annotations

import uuid
from collections.abc import Iterable

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.vr_furniture import VrFurniture
from app.websocket.protocol import canonical_transform
from app.services.office_interactions import retired_office_locator
from app.services.furniture_properties import normalize_properties, write_properties


async def replace_room_furniture(
    session: AsyncSession,
    *,
    room_id: str,
    user_id: str,
    furniture: Iterable[dict],
) -> list[VrFurniture]:
    """Replace a room snapshot in one transaction and return inserted rows."""
    prepared: list[VrFurniture] = []
    for raw in furniture:
        prefab = str(raw.get("prefab") or "").strip()
        if not prefab:
            raise ValueError("Furniture prefab is required")
        if retired_office_locator(prefab):
            continue
        properties = normalize_properties(raw.get('properties'))
        pos, rot, scale = canonical_transform(raw.get("pos"), raw.get("rot"), properties['upright'])
        prepared.append(
            VrFurniture(
                object_id=str(uuid.uuid4()),
                room_id=room_id,
                created_by=user_id,
                prefab_name=prefab,
                pos_x=pos["x"],
                pos_y=pos["y"],
                pos_z=pos["z"],
                rot_x=rot["x"],
                rot_y=rot["y"],
                rot_z=rot["z"],
                rot_w=rot["w"],
                scale_x=scale["x"],
                scale_y=scale["y"],
                scale_z=scale["z"],
                version=1,
            )
        )
        write_properties(prepared[-1], properties)

    try:
        await session.execute(
            delete(VrFurniture).where(VrFurniture.room_id == room_id)
        )
        session.add_all(prepared)
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    return prepared
