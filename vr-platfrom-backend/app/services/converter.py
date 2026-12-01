"""Enqueue model conversion tasks.

Supports two modes:
  - Celery (requires Redis) — distributed task queue, multi-worker
  - Local async queue (no Redis needed) — sequential single-worker with cooldown

CRITICAL: Local mode processes ONE task at a time with a cooldown between
conversions. Blender can consume 4-8GB RAM per conversion — concurrent
processing WILL crash the system.
"""
import asyncio
import gc
import os
import subprocess
import json
import shutil
import time
import traceback
import datetime
from sqlalchemy import text
from app.config import settings, PROJECT_ROOT
from app.database import async_session

# ---------------------------------------------------------------------------
# Try Celery; fall back to local queue if Redis is unavailable
# ---------------------------------------------------------------------------
_celery_available = False
convert_model_celery = None


def _check_celery_available():
    """Check if Celery + Redis are actually reachable.

    Import-only checks pass even when Redis is down — we need to verify
    broker connectivity with a short timeout to avoid blocking uploads.
    """
    global _celery_available, convert_model_celery
    if settings.conversion_mode == "local":
        return
    try:
        from celery_app.tasks.convert import convert_model as _celery_task
        convert_model_celery = _celery_task

        # Quick Redis ping to verify broker is reachable
        import redis
        r = redis.Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            socket_connect_timeout=1,
            socket_timeout=1,
        )
        r.ping()
        r.close()
        _celery_available = True
        print("[Converter] Using Celery task queue")
    except Exception:
        if settings.conversion_mode == "celery":
            raise RuntimeError("CONVERSION_MODE=celery requires a reachable Redis broker")
        print("[Converter] Celery unavailable — using local async queue")


# ---------------------------------------------------------------------------
# Local async conversion queue (fallback when no Redis/Celery)
# ---------------------------------------------------------------------------
_local_queue: asyncio.Queue = asyncio.Queue()
_local_busy = False
_current_task = None          # dict with scene_id, started_at, etc.
_cooldown_seconds = 3          # pause between conversions for OS memory reclaim
_max_queue_size = 20           # reject uploads when queue is too deep


def queue_status() -> dict:
    """Return current queue status for monitoring."""
    return {
        "busy": _local_busy,
        "queueSize": _local_queue.qsize(),
        "maxQueueSize": _max_queue_size,
        "mode": "celery" if _celery_available else "local",
        "currentTask": _current_task,
    }


async def _local_worker():
    """Process tasks ONE AT A TIME from the local queue.

    Strategic cooldown between tasks lets the OS reclaim memory from
    the previous Blender process before starting the next one.
    """
    global _local_busy, _current_task
    while True:
        task = await _local_queue.get()
        _local_busy = True
        scene_id, input_path, output_path, original_ext, options = task
        _current_task = {
            "sceneId": scene_id,
            "startedAt": datetime.datetime.utcnow().isoformat() + "Z",
        }
        try:
            await _run_conversion(scene_id, input_path, output_path, original_ext, options)
        except Exception as exc:
            print(f"[Converter] Local task failed for {scene_id}: {exc}")
        finally:
            _local_queue.task_done()
            _local_busy = False
            _current_task = None

            # Cooldown: let OS reclaim Blender's memory before next task
            if _local_queue.qsize() > 0:
                print(f"[Converter] Cooldown {_cooldown_seconds}s (queue: {_local_queue.qsize()})…")
                await asyncio.sleep(_cooldown_seconds)


_local_worker_task = None


def _start_local_worker():
    global _local_worker_task
    if _local_worker_task is None:
        _local_worker_task = asyncio.ensure_future(_local_worker())


# Run Celery availability check at import time
_check_celery_available()


# ---------------------------------------------------------------------------
# Conversion helpers (shared between Celery and local modes)
# ---------------------------------------------------------------------------

async def _update_scene_status(scene_id: str, status: str, **kwargs):
    """Update scene record in DB."""
    async with async_session() as session:
        parts = ["status = :status"]
        params = {"status": status, "id": scene_id}
        for key, val in kwargs.items():
            parts.append(f"{key} = :{key}")
            params[key] = val
        sql = f"UPDATE scenes SET {', '.join(parts)}, updated_at = NOW() WHERE id = :id"
        await session.execute(text(sql), params)
        await session.commit()


def _run_blender(input_path: str, output_path: str, collision_path: str, options: dict):
    """Spawn Blender in background mode (fresh process per task).

    Blender runs in a separate PROCESS (not in-process). When it exits, the OS
    reclaims all its memory. This is the key memory-safety guarantee.

    --factory-startup skips loading user prefs/startup file, reducing memory
    and avoiding stale state from previous sessions.
    """
    args = [
        settings.blender_path,
        "--background",
        "--factory-startup",
        "--python", settings.blender_script_path,
        "--", input_path, output_path,
        json.dumps(options),
    ]
    timeout_s = settings.blender_timeout_ms / 1000
    result = subprocess.run(args, capture_output=True, text=True,
                            encoding='utf-8', errors='replace',
                            timeout=timeout_s)

    if result.returncode != 0:
        stderr_tail = result.stderr[-2000:] if result.stderr else ""
        stdout_tail = result.stdout[-2000:] if result.stdout else ""
        raise RuntimeError(
            f"Blender exited with code {result.returncode}\n"
            f"=== stderr ===\n{stderr_tail}\n=== stdout ===\n{stdout_tail}"
        )

    lines = result.stdout.strip().split("\n")
    for line in reversed(lines):
        line = line.strip()
        if not line:
            continue
        try:
            data = json.loads(line)
            if isinstance(data, dict) and "ok" in data:
                if not data["ok"]:
                    raise RuntimeError(data.get("error", "Blender reported failure"))
                return
        except (json.JSONDecodeError, TypeError):
            continue


def _run_ifcconvert(input_path: str, output_path: str, threads: int = 1):
    """Spawn IfcConvert.exe for IFC → GLB."""
    args = [
        settings.ifcconvert_path,
        "--use-element-guids",
        "-j", str(threads),
        input_path, output_path,
    ]
    timeout_s = settings.ifcconvert_timeout_ms / 1000
    result = subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            text=True, encoding='utf-8', errors='replace',
                            timeout=timeout_s)

    if result.returncode != 0 or not os.path.exists(output_path):
        raise RuntimeError(
            result.stderr.strip()
            or f"IfcConvert exited with code {result.returncode}"
        )


def _cleanup_input(scene_id: str, input_path: str):
    """Remove uploaded input files after successful conversion to free disk space.

    For single files: delete the file directly.
    For ZIP extracts: input_path is a file inside uploads/{scene_id}/ —
    delete the entire scene directory (with all textures/MTL/etc.).
    """
    # Always try to remove the scene directory first (handles ZIP extracts).
    # For single-file uploads, the scene directory won't exist — that's fine.
    scene_dir = os.path.join(settings.uploads_dir, scene_id)
    if os.path.isdir(scene_dir):
        shutil.rmtree(scene_dir, ignore_errors=True)
        print(f"[Converter] Cleaned up scene dir: {scene_dir}")

    # Also remove the input file itself (handles single-file uploads where
    # the file lives directly in uploads/ without a scene-specific subdir).
    try:
        if os.path.isfile(input_path):
            os.unlink(input_path)
            print(f"[Converter] Cleaned up input file: {input_path}")
    except OSError as e:
        print(f"[Converter] Failed to cleanup input {input_path}: {e}")


def _cleanup_outputs(scene_id: str):
    """Delete partial output files from a failed conversion."""
    for name in [f"{scene_id}.glb", f"{scene_id}_collision.glb"]:
        p = os.path.join(settings.models_dir, name)
        try:
            if os.path.exists(p):
                os.unlink(p)
        except OSError:
            pass


def _generate_vhacd_collision(glb_path: str, collision_path: str, options: dict):
    """Generate V-HACD convex hull collision GLB from the main visual GLB.

    Loads the GLB exported by Blender, merges all sub-meshes, runs V-HACD
    convex decomposition, and exports each convex hull as a named mesh in a
    single collision GLB file.

    Runs in a thread executor (CPU-bound, no async needed).
    """
    import numpy as np
    import trimesh
    from vhacdx import compute_vhacd

    scene_or_mesh = trimesh.load(glb_path, force='mesh')

    if isinstance(scene_or_mesh, trimesh.Scene):
        meshes = list(scene_or_mesh.geometry.values())
    elif isinstance(scene_or_mesh, trimesh.Trimesh):
        meshes = [scene_or_mesh]
    else:
        print(f"[V-HACD] No meshes found in {glb_path}")
        return

    if not meshes:
        print("[V-HACD] Empty mesh list")
        return

    # Merge all sub-meshes into one (collision doesn't need material separation)
    all_verts = []
    all_faces = []
    offset = 0
    for m in meshes:
        all_verts.append(np.asarray(m.vertices, dtype=np.float64))
        all_faces.append(np.asarray(m.faces, dtype=np.uint32) + offset)
        offset += len(m.vertices)

    merged_verts = np.vstack(all_verts)
    merged_faces = np.vstack(all_faces).flatten()

    total_tris = len(merged_faces) // 3
    print(f"[V-HACD] Merged {len(meshes)} sub-meshes: {len(merged_verts)} verts, {total_tris} tris")

    # Decimate if very high-poly — V-HACD voxelization is resolution-based,
    # but reducing input faces lowers memory pressure during merging
    if total_tris > 100_000:
        try:
            merged = trimesh.Trimesh(vertices=merged_verts,
                                     faces=merged_faces.reshape(-1, 3))
            merged = merged.simplify_quadric_decimation(50_000)
            merged_verts = merged.vertices.astype(np.float64)
            merged_faces = merged.faces.astype(np.uint32).flatten()
            print(f"[V-HACD] Decimated to {len(merged_verts)} verts, {len(merged_faces) // 3} tris")
        except Exception as e:
            print(f"[V-HACD] Decimation skipped ({e}), using full mesh")

    # V-HACD convex decomposition
    vhacd_opts = options.get("vhacd", {})
    hulls = compute_vhacd(
        merged_verts,
        merged_faces,
        maxConvexHulls=vhacd_opts.get("maxHulls", 32),
        resolution=vhacd_opts.get("resolution", 400000),
        maxNumVerticesPerCH=vhacd_opts.get("maxVertsPerHull", 64),
    )

    print(f"[V-HACD] Decomposed into {len(hulls)} convex hulls")

    # Export hulls as named meshes in a single GLB
    hull_meshes = []
    for i, (hv, hf) in enumerate(hulls):
        m = trimesh.Trimesh(vertices=hv, faces=hf.reshape(-1, 3))
        m.name = f"hull_{i}"
        hull_meshes.append(m)

    col_scene = trimesh.Scene(hull_meshes)
    os.makedirs(os.path.dirname(collision_path) or ".", exist_ok=True)
    col_scene.export(collision_path)
    print(f"[V-HACD] Exported collision GLB: {collision_path} ({len(hulls)} hulls)")


async def _run_conversion(scene_id: str, input_path: str, output_path: str,
                          original_ext: str, options: dict):
    """Core conversion logic. Called by both Celery task and local worker."""
    started_at = datetime.datetime.utcnow()
    os.makedirs(settings.models_dir, exist_ok=True)

    await _update_scene_status(scene_id, "processing")

    loop = asyncio.get_running_loop()

    try:
        if original_ext == ".glb":
            await loop.run_in_executor(None, shutil.copyfile, input_path, output_path)
            method = "copy"
        elif original_ext == ".ifc":
            try:
                await loop.run_in_executor(
                    None, _run_ifcconvert, input_path, output_path, settings.ifcconvert_threads,
                )
            except Exception:
                if settings.ifcconvert_threads > 1:
                    print(f"[Converter] IfcConvert retry with -j 1 for {scene_id}")
                    await loop.run_in_executor(None, _run_ifcconvert, input_path, output_path, 1)
                else:
                    raise
            method = "ifcconvert"
        else:
            blender_opts = {
                "optimization": {
                    "enabled": options.get("optimization_enabled", True),
                    "mergeDistance": options.get("merge_distance", 0.0001),
                    "decimateRatio": options.get("decimate_ratio", 1.0),
                    "removeLoose": options.get("remove_loose", True),
                    "triangulate": options.get("triangulate", True),
                },
                "texture": {
                    "enabled": options.get("texture_enabled", True),
                    "maxSize": options.get("texture_max_size", 4096),
                    "format": options.get("texture_format", "NONE"),
                },
            }

            if options.get("compression_enabled", True) and options.get("draco_enabled", True):
                blender_opts["draco"] = {
                    "enabled": True,
                    "positionQuantization": options.get("draco_quantization_bits", 14),
                }

            # Pass OBJ export path to Blender for V-HACD post-processing
            collision_obj_path = None
            if options.get("collision_enabled", True):
                collision_obj_path = os.path.join(
                    settings.models_dir, f"{scene_id}_for_vhacd.obj",
                )
                blender_opts["collisionObjPath"] = collision_obj_path

            # Thumbnail — convention-based path, no DB column needed
            thumbnail_path = os.path.join(settings.models_dir, f"{scene_id}_thumb.png")
            blender_opts["thumbnailPath"] = thumbnail_path

            # Blender handles visual mesh only (no collision — done via V-HACD below)
            await loop.run_in_executor(
                None, _run_blender, input_path, output_path, "", blender_opts,
            )
            method = "blender"

            # V-HACD collision generation (after Blender, in Python)
            if options.get("collision_enabled", True) and collision_obj_path:
                collision_path = os.path.join(settings.models_dir, f"{scene_id}_collision.glb")
                try:
                    vhacd_opts = {
                        "vhacd": {
                            "maxHulls": options.get("collision_vhacd_max_hulls", 32),
                            "resolution": options.get("collision_vhacd_resolution", 400000),
                            "maxVertsPerHull": options.get("collision_vhacd_max_verts_per_hull", 64),
                        },
                    }
                    await loop.run_in_executor(
                        None, _generate_vhacd_collision, collision_obj_path, collision_path, vhacd_opts,
                    )
                    if os.path.exists(collision_path):
                        await _update_scene_status(
                            scene_id, "processing",
                            collision_path=f"/models/{scene_id}_collision.glb",
                        )
                except Exception as e:
                    print(f"[Converter] V-HACD collision failed for {scene_id}: {e}")
                finally:
                    # Clean up temp OBJ used for V-HACD input
                    try:
                        if os.path.exists(collision_obj_path):
                            os.unlink(collision_obj_path)
                    except OSError:
                        pass

        model_path = f"/models/{scene_id}.glb"
        elapsed_ms = int((datetime.datetime.utcnow() - started_at).total_seconds() * 1000)
        metadata = {
            "convertedAt": datetime.datetime.utcnow().isoformat() + "Z",
            "method": method,
            "totalTimeMs": elapsed_ms,
            "pipeline": {
                "optimization": options.get("optimization_enabled", True),
                "texture": options.get("texture_enabled", True),
                "compression": options.get("compression_enabled", True),
                "collision": options.get("collision_enabled", True),
            },
        }

        await _update_scene_status(
            scene_id, "completed",
            model_path=model_path,
            metadata=json.dumps(metadata),
        )
        print(f"[Converter] Success for {scene_id}: {model_path}")

        # Clean up uploaded input files to free disk space
        _cleanup_input(scene_id, input_path)

    except Exception as exc:
        _cleanup_outputs(scene_id)
        elapsed_ms = int((datetime.datetime.utcnow() - started_at).total_seconds() * 1000)
        error_msg = str(exc)[:2000]
        metadata = {
            "error": error_msg,
            "failedAt": datetime.datetime.utcnow().isoformat() + "Z",
            "totalTimeMs": elapsed_ms,
        }
        try:
            await _update_scene_status(scene_id, "failed", metadata=json.dumps(metadata))
        except Exception:
            pass
        print(f"[Converter] Failed for {scene_id}: {error_msg}")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def enqueue_conversion(scene_id: str, file_path: str, original_ext: str):
    """Enqueue a model conversion task.

    Uses Celery if available (distributed), otherwise falls back to a local
    asyncio.Queue with sequential processing and cooldown.

    Rejects uploads when the queue is full to prevent memory exhaustion
    from too many pending conversions.
    """
    input_path = os.path.join(PROJECT_ROOT, file_path.lstrip("/"))
    output_path = os.path.join(settings.models_dir, f"{scene_id}.glb")

    options = {
        "optimization_enabled": settings.pipeline_optimization_enabled,
        "merge_distance": settings.pipeline_merge_distance,
        "decimate_ratio": settings.pipeline_decimate_ratio,
        "remove_loose": settings.pipeline_remove_loose,
        "triangulate": settings.pipeline_triangulate,
        "texture_enabled": settings.pipeline_texture_enabled,
        "texture_max_size": settings.pipeline_texture_max_size,
        "texture_format": settings.pipeline_texture_format,
        "compression_enabled": settings.pipeline_compression_enabled,
        "draco_enabled": settings.pipeline_draco_enabled,
        "draco_quantization_bits": settings.pipeline_draco_quantization_bits,
        "collision_enabled": settings.pipeline_collision_enabled,
        "collision_vhacd_max_hulls": settings.pipeline_collision_vhacd_max_hulls,
        "collision_vhacd_resolution": settings.pipeline_collision_vhacd_resolution,
        "collision_vhacd_max_verts_per_hull": settings.pipeline_collision_vhacd_max_verts_per_hull,
    }

    if _celery_available and convert_model_celery:
        try:
            convert_model_celery.delay(scene_id, input_path, output_path, original_ext, options)
            print(f"[Converter] Enqueued scene {scene_id} (Celery)")
            return
        except Exception as exc:
            print(f"[Converter] Celery unavailable ({exc}) — falling back to local queue")

    _start_local_worker()

    qsize = _local_queue.qsize()
    if qsize >= _max_queue_size:
        print(f"[Converter] Queue full ({qsize}/{_max_queue_size}) — rejecting scene {scene_id}")
        raise RuntimeError(
            f"转换队列已满（{qsize}/{_max_queue_size}）。"
            f"请等待当前任务完成后再上传。预计需要 {qsize * 2} 分钟。"
        )

    _local_queue.put_nowait((scene_id, input_path, output_path, original_ext, options))
    print(f"[Converter] Enqueued scene {scene_id} (local queue: {qsize + 1}/{_max_queue_size})")

