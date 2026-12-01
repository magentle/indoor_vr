"""Server-authoritative room layout snapshots."""
from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.middleware.auth import get_current_user
from app.models.layout import Layout
from app.models.room import Room
from app.models.vr_furniture import VrFurniture
from app.schemas.layout import LayoutSaveRequest, LayoutUpdateRequest
from app.services.room_furniture import replace_room_furniture
from app.websocket.protocol import nested_furniture

router = APIRouter()


def _serialize_furniture(item: VrFurniture) -> dict:
    return nested_furniture(item)


def _to_layout_response(layout: Layout) -> dict:
    return {
        "id": layout.id,
        "room_id": layout.room_id,
        "name": layout.name,
        "description": layout.description,
        "furniture_data": layout.furniture_data or [],
        "created_by": layout.created_by,
        "created_at": layout.created_at,
        "updated_at": layout.updated_at,
    }


async def _get_active_room(session: AsyncSession, room_id: str) -> Room:
    result = await session.execute(
        select(Room).where(Room.id == room_id, Room.is_active.is_(True))
    )
    room = result.scalar_one_or_none()
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    return room


async def _get_layout(session: AsyncSession, layout_id: str) -> Layout:
    result = await session.execute(select(Layout).where(Layout.id == layout_id))
    layout = result.scalar_one_or_none()
    if not layout:
        raise HTTPException(status_code=404, detail="Layout not found")
    await _get_active_room(session, layout.room_id)
    return layout


async def _current_snapshot(session: AsyncSession, room_id: str) -> list[dict]:
    result = await session.execute(
        select(VrFurniture)
        .where(VrFurniture.room_id == room_id)
        .order_by(VrFurniture.id)
    )
    return [_serialize_furniture(item) for item in result.scalars().all()]


def _require_layout_manager(layout: Layout, room: Room, user: dict) -> None:
    if user["userId"] not in {layout.created_by, room.created_by}:
        raise HTTPException(
            status_code=403,
            detail="Only the layout creator or room owner can manage it",
        )


@router.post("/api/rooms/{room_id}/layouts", status_code=status.HTTP_201_CREATED)
async def save_layout(
    room_id: str,
    body: LayoutSaveRequest,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
):
    await _get_active_room(session, room_id)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    layout = Layout(
        id=str(uuid.uuid4()),
        room_id=room_id,
        name=body.name.strip(),
        description=body.description,
        furniture_data=await _current_snapshot(session, room_id),
        created_by=user["userId"],
        created_at=now,
        updated_at=now,
    )
    session.add(layout)
    await session.commit()
    return _to_layout_response(layout)


@router.get("/api/rooms/{room_id}/layouts")
async def list_layouts(
    room_id: str,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
):
    del user
    await _get_active_room(session, room_id)
    result = await session.execute(
        select(Layout)
        .where(Layout.room_id == room_id)
        .order_by(Layout.created_at.desc())
    )
    return {"data": [_to_layout_response(item) for item in result.scalars().all()]}


@router.get("/api/layouts/{layout_id}")
async def get_layout(
    layout_id: str,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
):
    del user
    return _to_layout_response(await _get_layout(session, layout_id))


@router.put("/api/layouts/{layout_id}")
async def update_layout(
    layout_id: str,
    body: LayoutUpdateRequest,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
):
    layout = await _get_layout(session, layout_id)
    room = await _get_active_room(session, layout.room_id)
    _require_layout_manager(layout, room, user)
    if body.name is not None:
        layout.name = body.name.strip()
    if body.description is not None:
        layout.description = body.description
    layout.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    await session.commit()
    return _to_layout_response(layout)


@router.post("/api/layouts/{layout_id}/overwrite")
async def overwrite_layout(
    layout_id: str,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
):
    layout = await _get_layout(session, layout_id)
    room = await _get_active_room(session, layout.room_id)
    _require_layout_manager(layout, room, user)
    layout.furniture_data = await _current_snapshot(session, layout.room_id)
    layout.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    await session.commit()
    return _to_layout_response(layout)


@router.post("/api/layouts/{layout_id}/apply")
async def apply_layout(
    layout_id: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
):
    layout = await _get_layout(session, layout_id)
    await replace_room_furniture(
        session,
        room_id=layout.room_id,
        user_id=user["userId"],
        furniture=layout.furniture_data or [],
    )

    manager = getattr(request.app.state, "ws_manager", None)
    if manager:
        manager.release_room_locks(layout.room_id)
        await manager.broadcast_sync_full(layout.room_id)
    return {"ok": True, "layout_id": layout.id, "room_id": layout.room_id}


@router.delete("/api/layouts/{layout_id}")
async def delete_layout(
    layout_id: str,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
):
    layout = await _get_layout(session, layout_id)
    room = await _get_active_room(session, layout.room_id)
    _require_layout_manager(layout, room, user)
    await session.delete(layout)
    await session.commit()
    return {"ok": True, "id": layout_id}
