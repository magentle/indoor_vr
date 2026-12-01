"""Authenticated room-scoped AI layout generation."""
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_session
from app.middleware.auth import get_current_user
from app.models.room import Room
from app.schemas.ai_layout import AILayoutGenerateRequest, AILayoutGenerateResponse
from app.services.ai_layout import (
    AILayoutInvalidResponse,
    AILayoutService,
    AILayoutUnavailable,
)
from app.services.empty_room_asset import AI_EMPTY_ROOM_SCENE_ID
from app.services.furniture_proxy import FurnitureProxy, FurnitureServiceUnavailable
from app.services.room_furniture import replace_room_furniture

logger = logging.getLogger(__name__)

router = APIRouter()
ai_layout_service = AILayoutService(settings)
furniture_proxy = FurnitureProxy(settings)


@router.post(
    "/api/rooms/{room_id}/ai-layout",
    response_model=AILayoutGenerateResponse,
)
async def generate_ai_layout(
    room_id: str,
    body: AILayoutGenerateRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
):
    result = await session.execute(
        select(Room).where(Room.id == room_id, Room.is_active.is_(True))
    )
    room = result.scalar_one_or_none()
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")

    manager = getattr(request.app.state, "ws_manager", None)
    if not manager or not manager.is_account_in_room(room_id, user["userId"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Join the room before generating an AI layout",
        )

    try:
        upstream = await ai_layout_service.generate(body)
        try:
            known_model_ids = await furniture_proxy.fetch_catalog_ids()
        except FurnitureServiceUnavailable:
            # Without the full catalogue we fall back to the ids the browser
            # sent, which is weaker but still rejects assets nobody can load.
            logger.warning(
                "AI layout for room %s validated against the client catalogue only",
                room_id,
                exc_info=True,
            )
            known_model_ids = None
        normalized = ai_layout_service.normalize(
            upstream,
            body,
            # Only the procedurally drawn AI blank room may adopt the upstream's
            # floor plan. Scanned rooms must keep the dimensions already shared
            # with Unity, which renders their geometry at a fixed size.
            allow_room_resize=room.scene_id == AI_EMPTY_ROOM_SCENE_ID,
            known_model_ids=known_model_ids,
        )
    except AILayoutUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except AILayoutInvalidResponse as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    if not normalized["complete"]:
        logger.warning(
            "AI layout for room %s is incomplete (status=%r, %d furniture, %d skipped)",
            room_id,
            normalized["status"],
            len(normalized["furniture"]),
            len(normalized["skipped"]),
        )
    if normalized["skipped"]:
        logger.info(
            "AI layout for room %s skipped %d item(s): %s",
            room_id,
            len(normalized["skipped"]),
            "; ".join(normalized["skipped"][:10]),
        )

    if room.scene_id == AI_EMPTY_ROOM_SCENE_ID:
        # Store the adopted floor plan in the same transaction as the furniture
        # snapshot. `replace_room_furniture` commits, so a reload or another
        # client receives exactly the room the AI designed.
        dimensions = normalized["room"]
        room.room_width = dimensions.width
        room.room_depth = dimensions.depth
        room.room_height = dimensions.height

    await replace_room_furniture(
        session,
        room_id=room_id,
        user_id=user["userId"],
        furniture=normalized["furniture"],
    )
    manager.release_room_locks(room_id)
    await manager.broadcast_sync_full(room_id)
    return {
        "conversation_id": normalized["conversation_id"],
        "summary": normalized["summary"],
        "design_decisions": normalized["design_decisions"],
        "skipped": normalized["skipped"],
        "furniture_count": len(normalized["furniture"]),
        "room": normalized["room"],
        "status": normalized["status"],
        "complete": normalized["complete"],
    }
