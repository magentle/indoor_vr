"""Celery tasks for 3D model conversion.

Each task spawns a fresh Blender/IfcConvert process (process-per-task
isolation) to prevent the memory leak documented in section 9 of the
framework document.
"""
import json
import os
import shutil
import subprocess
import traceback
from pathlib import Path
from celery_app import celery_app
from app.config import settings

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _update_scene_status(scene_id: str, status: str, **kwargs):
    """Synchronous DB update helper (called from Celery task)."""
    import asyncio
    from app.database import async_session, engine
    from sqlalchemy import text

    async def _update():
        async with async_session() as session:
            parts = ["status = :status"]
            params = {"status": status, "id": scene_id}
            for key, val in kwargs.items():
                parts.append(f"{key} = :{key}")
                params[key] = val
            sql = f"UPDATE scenes SET {', '.join(parts)}, updated_at = NOW() WHERE id = :id"
            await session.execute(text(sql), params)
            await session.commit()

    asyncio.run(_update())


def run_blender(input_path: str, output_path: str, collision_path: str, options: dict):
    """Spawn Blender in background mode for format conversion."""
    args = [
        settings.blender_path,
        "--background",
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

    # Parse stdout for {"ok": true/false} (scan from end for Draco INFO lines)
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
    # No JSON result found but exit code 0 — treat as success


def run_ifcconvert(input_path: str, output_path: str, threads: int = 1):
    """Spawn IfcConvert.exe for IFC → GLB conversion."""
    args = [
        settings.ifcconvert_path,
        "--use-element-guids",
        "-j", str(threads),
        input_path, output_path,
    ]
    timeout_s = settings.ifcconvert_timeout_ms / 1000
    result = subprocess.run(args, capture_output=True, text=True,
                            encoding='utf-8', errors='replace',
                            timeout=timeout_s)

    if result.returncode != 0 or not os.path.exists(output_path):
        raise RuntimeError(
            result.stdout.strip() or result.stderr.strip()
            or f"IfcConvert exited with code {result.returncode}"
        )


def _cleanup_outputs(scene_id: str):
    """Delete partial output files from a failed conversion."""
    models_dir = settings.models_dir
    for name in [f"{scene_id}.glb", f"{scene_id}_collision.glb"]:
        p = os.path.join(models_dir, name)
        try:
            if os.path.exists(p):
                os.unlink(p)
        except OSError:
            pass


@celery_app.task(bind=True, max_retries=1, acks_late=True)
def convert_model(self, scene_id: str, input_path: str, output_path: str,
                   original_ext: str, options: dict):
    """Convert an uploaded 3D file to GLB.

    Each invocation spawns a fresh subprocess — no in-process Blender reuse.
    """
    os.makedirs(settings.models_dir, exist_ok=True)

    _update_scene_status(scene_id, "processing")

    try:
        if original_ext == ".glb":
            shutil.copyfile(input_path, output_path)
            method = "copy"
        elif original_ext == ".ifc":
            try:
                run_ifcconvert(input_path, output_path, settings.ifcconvert_threads)
            except Exception:
                if settings.ifcconvert_threads > 1:
                    print(f"[Converter] IfcConvert retry with -j 1 for {scene_id}")
                    run_ifcconvert(input_path, output_path, 1)
                else:
                    raise
            method = "ifcconvert"
        else:
            collision_path = os.path.join(settings.models_dir, f"{scene_id}_collision.glb")

            # Build pipeline options dict (matching existing blenderOptions)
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

            c_opts = options
            if c_opts.get("collision_enabled", True):
                blender_opts["collision"] = {
                    "enabled": True,
                    "octreeDepth": c_opts.get("collision_octree_depth", 4),
                    "decimateRatio": c_opts.get("collision_decimate_ratio", 0.3),
                    "maxFaces": c_opts.get("collision_max_faces", 20000),
                    "maxTotalFaces": c_opts.get("collision_max_total_faces", 300000),
                    "outputPath": collision_path,
                }

            # Add Draco export options directly in Blender (no post-process)
            if options.get("compression_enabled", True) and options.get("draco_enabled", True):
                blender_opts["draco"] = {
                    "enabled": True,
                    "positionQuantization": options.get("draco_quantization_bits", 14),
                }

            run_blender(input_path, output_path, collision_path, blender_opts)
            method = "blender"

            # Save collision path if generated
            if os.path.exists(collision_path):
                _update_scene_status(scene_id, "processing",
                                     collision_path=f"/models/{scene_id}_collision.glb")

        model_path = f"/models/{scene_id}.glb"

        import datetime
        metadata = {
            "convertedAt": datetime.datetime.utcnow().isoformat() + "Z",
            "method": method,
            "pipeline": {
                "optimization": options.get("optimization_enabled", True),
                "texture": options.get("texture_enabled", True),
                "compression": options.get("compression_enabled", True),
                "collision": options.get("collision_enabled", True),
            },
        }

        _update_scene_status(
            scene_id, "completed",
            model_path=model_path,
            metadata=json.dumps(metadata),
        )

        print(f"[Converter] Success for {scene_id}: {model_path}")
        return {"status": "completed", "scene_id": scene_id, "method": method}

    except Exception as exc:
        _cleanup_outputs(scene_id)
        error_msg = str(exc)[:2000]
        metadata = {
            "error": error_msg,
            "failedAt": __import__("datetime").datetime.utcnow().isoformat() + "Z",
        }
        try:
            _update_scene_status(scene_id, "failed", metadata=json.dumps(metadata))
        except Exception:
            pass
        print(f"[Converter] Failed for {scene_id}: {error_msg}")
        raise
