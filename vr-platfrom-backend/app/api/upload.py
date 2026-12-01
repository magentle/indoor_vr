"""POST /api/upload — multipart 3D model file upload.

Supports single files and ZIP archives (OBJ+MTL+textures packed together).
"""
import hashlib
import os
import shutil
import tempfile
import zipfile
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_session
from app.models.scene import Scene
from app.schemas.scene import SceneResponse
from app.middleware.auth import get_current_user
from app.services.auth import new_uuid
from app.services.upload import validate_extension, validate_size, sanitize_filename
from app.services.converter import enqueue_conversion
from app.config import settings, PROJECT_ROOT

router = APIRouter()


@router.post("/api/upload", status_code=201, response_model=SceneResponse)
async def upload(
    file: UploadFile = File(...),
    name: str = Form(""),
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if not file or not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No file provided",
        )

    try:
        ext = validate_extension(file.filename)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    # Reject oversized uploads before buffering the whole body in memory.
    declared_size = getattr(file, "size", None)
    if declared_size is not None:
        try:
            validate_size(declared_size)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=str(exc),
            ) from exc

    content = await file.read()

    try:
        validate_size(len(content))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(exc),
        ) from exc

    # Dedup: reject same user uploading identical content within 30 seconds
    content_hash = hashlib.sha256(content).hexdigest()
    dedup_cutoff = datetime.utcnow() - timedelta(seconds=30)
    dup_result = await session.execute(
        select(Scene.id).where(
            Scene.user_id == current_user["userId"],
            Scene.original_filename == file.filename,
            Scene.created_at >= dedup_cutoff,
        )
    )
    if dup_result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="该文件刚刚已上传，请等待转换完成后再试",
        )

    scene_id = new_uuid()
    scene_name = name.strip() if name else file.filename.rsplit(".", 1)[0]

    os.makedirs(settings.uploads_dir, exist_ok=True)
    safe_name = sanitize_filename(file.filename)

    if ext == ".zip":
        # ZIP archive: extract and find the main 3D model file
        with tempfile.TemporaryDirectory() as tmpdir:
            zip_path = os.path.join(tmpdir, "upload.zip")
            with open(zip_path, "wb") as f:
                f.write(content)

            try:
                with zipfile.ZipFile(zip_path, "r") as zf:
                    zf.extractall(tmpdir)
            except zipfile.BadZipFile as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Uploaded file is not a valid ZIP archive",
                ) from exc

            # Find the main 3D model file
            main_file = None
            main_ext = None
            for root, dirs, files in os.walk(tmpdir):
                for fname in files:
                    fext = os.path.splitext(fname)[1].lower()
                    if fext in (".obj", ".fbx", ".glb", ".gltf", ".stl", ".ply", ".abc"):
                        # Prefer non-system files
                        if not fname.startswith("."):
                            main_file = os.path.join(root, fname)
                            main_ext = fext
                            break
                if main_file:
                    break

            if main_file is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="ZIP archive contains no supported 3D model file (.obj/.fbx/.glb/etc)",
                )

            # Copy all extracted files to a scene-specific directory
            scene_dir = os.path.join(settings.uploads_dir, f"{scene_id}")
            os.makedirs(scene_dir, exist_ok=True)

            for root, dirs, files in os.walk(tmpdir):
                rel_root = os.path.relpath(root, tmpdir)
                dest_root = os.path.join(scene_dir, rel_root) if rel_root != "." else scene_dir
                os.makedirs(dest_root, exist_ok=True)
                for fname in files:
                    if fname == "upload.zip":
                        continue
                    src = os.path.join(root, fname)
                    dst = os.path.join(dest_root, fname)
                    shutil.copy2(src, dst)

            # Store the relative path to the main model file
            main_rel = os.path.relpath(main_file, tmpdir)
            stored_path = f"/uploads/{scene_id}/{main_rel.replace(os.sep, '/')}"
            ext = main_ext
            original_filename = os.path.basename(main_file)
    else:
        # Single file upload (no dependencies)
        stored_name = f"{scene_id}_{safe_name}"
        dest = os.path.join(settings.uploads_dir, stored_name)
        with open(dest, "wb") as f:
            f.write(content)
        stored_path = f"/uploads/{stored_name}"

    scene = Scene(
        id=scene_id,
        name=scene_name,
        original_filename=file.filename if ext != ".zip" else original_filename,
        file_path=stored_path,
        status="uploaded",
        user_id=current_user["userId"] if current_user else None,
    )
    session.add(scene)
    await session.commit()
    await session.refresh(scene)

    enqueue_conversion(scene_id, stored_path, ext)

    return scene
