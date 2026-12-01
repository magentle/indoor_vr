"""Public collaboration room endpoints."""
from datetime import datetime, timezone
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.middleware.auth import get_current_user
from app.models.layout import Layout
from app.models.room import Room
from app.models.scene import Scene
from app.models.vr_furniture import VrFurniture
from app.schemas.room import RoomCreateRequest, RoomResponse
from app.services.demo_furniture import demo_id_for_scene, demo_units, seed_demo_furniture

router = APIRouter()
logger = logging.getLogger(__name__)


def _online_count(request: Request, room_id: str) -> int:
    manager = getattr(request.app.state, "ws_manager", None)
    return len(manager.get_room_users(room_id)) if manager else 0


def _to_room_response(
    room: Room,
    *,
    scene_name: str | None = None,
    scene_is_system: bool = False,
    online_count: int = 0,
) -> dict:
    return {
        "id": room.id,
        "name": room.name,
        "scene_id": room.scene_id,
        "created_by": room.created_by,
        "is_active": room.is_active,
        "is_system": room.is_system,
        "scene_name": scene_name,
        "scene_is_system": scene_is_system,
        "online_count": online_count,
        "room_width": room.room_width,
        "room_depth": room.room_depth,
        "room_height": room.room_height,
        "created_at": room.created_at,
        "updated_at": room.updated_at,
    }


@router.post("/api/rooms", status_code=status.HTTP_201_CREATED, response_model=RoomResponse)
async def create_room(
    body: RoomCreateRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
):
    result = await session.execute(select(Scene).where(Scene.id == body.scene_id))
    scene = result.scalar_one_or_none()
    if not scene:
        raise HTTPException(status_code=404, detail="Scene not found")
    if not scene.is_system and scene.user_id != user["userId"]:
        raise HTTPException(status_code=403, detail="Only the scene owner can create this room")
    if scene.status != "completed":
        raise HTTPException(status_code=409, detail="Scene conversion is not completed")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    room = Room(
        id=str(uuid.uuid4()),
        name=body.name.strip(),
        scene_id=scene.id,
        created_by=user["userId"],
        is_active=True,
        is_system=False,
        created_at=now,
        updated_at=now,
    )
    session.add(room)
    await session.commit()

    # Bundled demo props live inside the room shell mesh; publish them as
    # editable furniture rows. A failure here must not lose the room itself.
    try:
        seeded = await seed_demo_furniture(
            session,
            room_id=room.id,
            scene=scene,
            created_by=user["userId"],
        )
        if demo_units(demo_id_for_scene(scene)):
            room.demo_furniture_initialized = True
            await session.commit()
            await session.refresh(room)
            logger.info("room %s seeded with %d demo props", room.id, seeded)
    except Exception:  # noqa: BLE001 - room creation already succeeded
        await session.rollback()
        logger.exception("demo furniture seeding failed for room %s", room.id)

    return _to_room_response(
        room,
        scene_name=scene.name,
        scene_is_system=scene.is_system,
        online_count=_online_count(request, room.id),
    )


@router.get("/api/rooms")
async def list_rooms(
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
):
    del user
    result = await session.execute(
        select(Room, Scene.name, Scene.is_system)
        .outerjoin(Scene, Scene.id == Room.scene_id)
        .where(Room.is_active.is_(True), Room.is_system.is_(False))
        .order_by(Room.created_at.desc())
    )
    return {
        "data": [
            _to_room_response(
                room,
                scene_name=scene_name,
                scene_is_system=bool(scene_is_system),
                online_count=_online_count(request, room.id),
            )
            for room, scene_name, scene_is_system in result.all()
        ]
    }


@router.get("/api/rooms/{room_id}", response_model=RoomResponse)
async def get_room(
    room_id: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
):
    del user
    result = await session.execute(
        select(Room, Scene.name, Scene.is_system)
        .outerjoin(Scene, Scene.id == Room.scene_id)
        .where(Room.id == room_id, Room.is_active.is_(True))
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Room not found")
    room, scene_name, scene_is_system = row
    return _to_room_response(
        room,
        scene_name=scene_name,
        scene_is_system=bool(scene_is_system),
        online_count=_online_count(request, room.id),
    )


@router.delete("/api/rooms/{room_id}")
async def delete_room(
    room_id: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
):
    result = await session.execute(select(Room).where(Room.id == room_id))
    room = result.scalar_one_or_none()
    if not room or not room.is_active:
        raise HTTPException(status_code=404, detail="Room not found")
    if room.is_system:
        raise HTTPException(status_code=403, detail="System rooms cannot be deleted")
    if room.created_by != user["userId"]:
        raise HTTPException(status_code=403, detail="Only the room owner can delete it")

    await session.execute(delete(VrFurniture).where(VrFurniture.room_id == room_id))
    await session.execute(delete(Layout).where(Layout.room_id == room_id))
    room.is_active = False
    await session.commit()

    manager = getattr(request.app.state, "ws_manager", None)
    if manager:
        await manager.close_room(room_id, reason="Room deleted")
    return {"ok": True, "id": room_id}
