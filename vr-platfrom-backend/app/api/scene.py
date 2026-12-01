"""GET /api/scenes, GET /api/scene/:id, GET /api/scene/:id/status, DELETE /api/scene/:id."""
import os
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import or_, select
from app.database import get_session
from app.models.scene import Scene
from app.models.room import Room
from app.schemas.scene import SceneResponse, SceneStatusResponse, DeleteSceneResponse
from app.middleware.auth import get_current_user
from app.config import PROJECT_ROOT

router = APIRouter(dependencies=[Depends(get_current_user)])


def _cleanup_scene_files(scene: Scene):
    for rel_path in [scene.file_path, scene.model_path, scene.collision_path]:
        if not rel_path:
            continue
        abs_path = os.path.join(PROJECT_ROOT, rel_path.lstrip("/"))
        try:
            if os.path.exists(abs_path):
                os.unlink(abs_path)
        except OSError:
            pass


@router.get("/api/scenes", response_model=List[SceneResponse])
async def list_scenes(
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(
        select(Scene)
        .where(
            or_(
                Scene.user_id == current_user["userId"],
                Scene.is_system.is_(True),
            )
        )
        .order_by(Scene.is_system.asc(), Scene.created_at.desc(), Scene.name.asc())
    )
    return list(result.scalars().all())


@router.get("/api/scene/{scene_id}", response_model=SceneResponse)
async def get_scene(
    scene_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(select(Scene).where(Scene.id == scene_id))
    scene = result.scalar_one_or_none()
    if not scene:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scene not found")
    if not scene.is_system and scene.user_id and scene.user_id != current_user["userId"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    return scene


@router.get("/api/scene/{scene_id}/status", response_model=SceneStatusResponse)
async def get_scene_status(
    scene_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(select(Scene).where(Scene.id == scene_id))
    scene = result.scalar_one_or_none()
    if not scene:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scene not found")
    if not scene.is_system and scene.user_id and scene.user_id != current_user["userId"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    return {"id": scene.id, "status": scene.status, "updatedAt": scene.updated_at}


@router.delete("/api/scene/{scene_id}", response_model=DeleteSceneResponse)
async def delete_scene(
    scene_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(select(Scene).where(Scene.id == scene_id))
    scene = result.scalar_one_or_none()
    if not scene:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scene not found")
    if scene.is_system:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="System example scenes cannot be deleted",
        )
    if scene.user_id and scene.user_id != current_user["userId"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    room_result = await session.execute(
        select(Room).where(
            Room.scene_id == scene_id,
            Room.is_active.is_(True),
        )
    )
    if room_result.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Scene is referenced by an active room",
        )

    _cleanup_scene_files(scene)
    await session.delete(scene)
    await session.commit()
    return {"ok": True, "id": scene_id}
