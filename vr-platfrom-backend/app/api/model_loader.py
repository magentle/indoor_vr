"""Local scan assets, authenticated proxy assets, and Unity model loaders."""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.furniture import furniture_proxy
from app.config import PROJECT_ROOT, settings
from app.database import get_session
from app.middleware.auth import get_current_user
from app.models.room import Room
from app.models.scene import Scene
from app.schemas.load_model import LoadModelRequest
from app.services.furniture_proxy import (
    FurnitureAssetNotFound,
    FurnitureProxyError,
    FurnitureServiceUnavailable,
)
from app.services.empty_room_asset import AI_EMPTY_ROOM_SCENE_ID, empty_room_glb

router = APIRouter()


_EMPTY_PNG = bytes([
    0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A,
    0x00, 0x00, 0x00, 0x0D, 0x49, 0x48, 0x44, 0x52,
    0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01,
    0x08, 0x06, 0x00, 0x00, 0x00, 0x1F, 0x15, 0xC4,
    0x89, 0x00, 0x00, 0x00, 0x0A, 0x49, 0x44, 0x41,
    0x54, 0x78, 0x9C, 0x63, 0x00, 0x00, 0x00, 0x02,
    0x00, 0x01, 0xE5, 0x27, 0xDE, 0xFC, 0x00, 0x00,
    0x00, 0x00, 0x49, 0x45, 0x4E, 0x44, 0xAE, 0x42,
    0x60, 0x82,
])


async def _scene(session: AsyncSession, scene_id: str) -> Scene | None:
    result = await session.execute(select(Scene).where(Scene.id == scene_id))
    return result.scalar_one_or_none()


def _local_asset_path(scene: Scene, asset_type: str) -> Path | None:
    # Bundled suite geometry and collision are versioned together. Old generated
    # copies in models/ must not override the repaired shell.
    if scene.is_system and scene.id == 'demo-Hotel_suite' and asset_type in {'model', 'collision'}:
        folder = 'models' if asset_type == 'model' else 'collisions'
        bundled = PROJECT_ROOT / 'planner/public/assets' / folder / 'Hotel_suite.glb'
        if bundled.is_file():
            return bundled
    if asset_type == "model":
        converted = Path(settings.models_dir) / f"{scene.id}.glb"
        if converted.is_file():
            return converted
        candidate = PROJECT_ROOT / scene.file_path.lstrip("/\\")
        return candidate if candidate.is_file() else None
    if asset_type == "collision":
        candidate = Path(settings.models_dir) / f"{scene.id}_collision.glb"
        if not candidate.is_file() and scene.is_system and scene.id in {
            "demo-Hotel_compact", "demo-Hotel_twin", "demo-Hotel_suite"
        }:
            candidate = PROJECT_ROOT / "planner/public/assets/collisions" / f"{scene.id[5:]}.glb"
        return candidate if candidate.is_file() else None
    return None


async def _can_access_scene(session: AsyncSession, scene: Scene, user_id: str) -> bool:
    if scene.is_system:
        return True
    if scene.user_id == user_id:
        return True
    result = await session.execute(
        select(Room.id).where(
            Room.scene_id == scene.id,
            Room.is_active.is_(True),
        )
    )
    return result.first() is not None


def _proxy_error(exc: FurnitureProxyError) -> HTTPException:
    if isinstance(exc, FurnitureAssetNotFound):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, FurnitureServiceUnavailable):
        return HTTPException(status_code=503, detail=str(exc))
    return HTTPException(status_code=502, detail=str(exc))


@router.post("/api/assets/model")
async def authenticated_model(
    body: LoadModelRequest,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
):
    scene = await _scene(session, body.id)
    if scene:
        if not await _can_access_scene(session, scene, user["userId"]):
            raise HTTPException(status_code=403, detail="Access denied")
        if scene.id == AI_EMPTY_ROOM_SCENE_ID and body.type in {"model", "collision"}:
            return Response(empty_room_glb(), media_type="model/gltf-binary")
        path = _local_asset_path(scene, body.type)
        if not path:
            raise HTTPException(status_code=404, detail="Scene asset not found")
        return FileResponse(path, media_type="model/gltf-binary", filename=path.name)

    try:
        data = await furniture_proxy.fetch_model(body.id, body.type)
    except FurnitureProxyError as exc:
        raise _proxy_error(exc) from exc
    return Response(data, media_type="model/gltf-binary")


@router.get("/api/assets/thumbnail/{model_id}")
async def authenticated_thumbnail(
    model_id: str,
    user: dict = Depends(get_current_user),
):
    del user
    try:
        data, mime = await furniture_proxy.fetch_thumbnail(model_id)
    except FurnitureProxyError as exc:
        raise _proxy_error(exc) from exc
    return Response(data, media_type=mime)


@router.post("/load_model")
async def load_model(
    body: LoadModelRequest,
    session: AsyncSession = Depends(get_session),
):
    scene = await _scene(session, body.id)
    if scene:
        if scene.id == AI_EMPTY_ROOM_SCENE_ID and body.type in {"model", "collision"}:
            return Response(empty_room_glb(), media_type="model/gltf-binary")
        path = _local_asset_path(scene, body.type)
        if not path:
            raise HTTPException(status_code=404, detail="Scene asset not found")
        return FileResponse(path, media_type="model/gltf-binary", filename=path.name)
    try:
        data = await furniture_proxy.fetch_model(body.id, body.type)
    except FurnitureProxyError as exc:
        raise _proxy_error(exc) from exc
    return Response(data, media_type="model/gltf-binary")


@router.get("/load_texture/{texture_id}")
async def load_texture(texture_id: str):
    for extension, mime in ((".png", "image/png"), (".jpg", "image/jpeg"), (".jpeg", "image/jpeg")):
        path = Path(settings.uploads_dir) / f"{texture_id}{extension}"
        if path.is_file():
            return FileResponse(path, media_type=mime)
    return Response(_EMPTY_PNG, media_type="image/png")


@router.get("/load_thumbnail/{model_id}")
async def load_thumbnail(model_id: str):
    path = Path(settings.models_dir) / f"{model_id}_thumb.png"
    if path.is_file():
        return FileResponse(path, media_type="image/png")
    try:
        data, mime = await furniture_proxy.fetch_thumbnail(model_id)
        return Response(data, media_type=mime)
    except FurnitureProxyError:
        return Response(_EMPTY_PNG, media_type="image/png")
