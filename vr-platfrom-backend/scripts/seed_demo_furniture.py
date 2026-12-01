"""Publish bundled demo props as editable furniture for existing rooms.

Rooms created before the seeder shipped (or created while the catalogue was
missing) get their demo props backfilled here. Idempotent: rooms whose props
already exist are left untouched, so an edited layout is never reset.

Usage:
    python scripts/seed_demo_furniture.py           # backfill every room
    python scripts/seed_demo_furniture.py --dry-run  # report only
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.database import async_session  # noqa: E402
from app.models.room import Room  # noqa: E402
from app.models.scene import Scene  # noqa: E402
from app.services.demo_furniture import (  # noqa: E402
    demo_id_for_scene,
    demo_units,
    seed_demo_furniture,
)


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="report without writing")
    parser.add_argument("--room", help="only this room id")
    args = parser.parse_args()

    async with async_session() as session:
        statement = (
            select(Room, Scene)
            .outerjoin(Scene, Scene.id == Room.scene_id)
            .where(Room.is_active.is_(True))
            .order_by(Room.created_at)
        )
        if args.room:
            statement = statement.where(Room.id == args.room)

        rows = (await session.execute(statement)).all()
        planned = 0
        for room, scene in rows:
            demo_id = demo_id_for_scene(scene)
            units = demo_units(demo_id)
            if not units:
                print(f"skip  {room.id}  {room.name!r}  (no demo catalogue)")
                continue
            if args.dry_run:
                planned += len(units)
                print(f"plan  {room.id}  {room.name!r}  demo={demo_id} units={len(units)}")
                continue
            added = await seed_demo_furniture(
                session,
                room_id=room.id,
                scene=scene,
                created_by=room.created_by,
            )
            await session.commit()
            planned += added
            print(f"seed  {room.id}  {room.name!r}  demo={demo_id} added={added}")

    await session.close()
    print(f"\ntotal props {'planned' if args.dry_run else 'inserted'}: {planned}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
