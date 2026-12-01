"""Batch test: Convert all OBJ models in JEH5455799566_obj through the pipeline.

Tests the full conversion flow (import → optimize → export GLB) for each model.
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEST_MODELS_DIR = PROJECT_ROOT / "test_models" / "JEH5455799566_obj"
MODELS_OUTPUT_DIR = PROJECT_ROOT / "models"
os.makedirs(MODELS_OUTPUT_DIR, exist_ok=True)

# Find Blender
from app.config import settings


def find_blender():
    """Find Blender executable."""
    blender_path = settings.blender_path
    if os.path.isfile(blender_path):
        return blender_path
    # Try common paths
    candidates = [
        r"D:\Blender\blender.exe",
        r"C:\Program Files\Blender Foundation\Blender 4.3\blender.exe",
        r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe",
        r"C:\Program Files\Blender Foundation\Blender 4.1\blender.exe",
        r"C:\Program Files\Blender Foundation\Blender 4.0\blender.exe",
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return None


def prepare_working_dir(model_dir: Path, work_dir: Path):
    """Copy OBJ, MTL, and textures to a working directory with correct structure."""
    source_dir = model_dir / "source"
    textures_dir = model_dir / "textures"

    if not source_dir.exists():
        print(f"  SKIP: No source/ directory in {model_dir.name}")
        return None

    obj_files = list(source_dir.glob("*.obj"))
    if not obj_files:
        print(f"  SKIP: No .obj file in {source_dir}")
        return None

    obj_file = obj_files[0]

    # Copy OBJ to work dir
    shutil.copy2(obj_file, work_dir / obj_file.name)

    # Copy MTL to work dir
    for mtl in source_dir.glob("*.mtl"):
        dest = work_dir / mtl.name
        shutil.copy2(mtl, dest)
        # Fix texture paths in MTL (make them relative to work dir)
        content = mtl.read_text(encoding="utf-8", errors="replace")
        # Replace texture paths to point to work_dir/textures/
        fixed = content
        for tex_ext in (".jpg", ".jpeg", ".png", ".bmp", ".tga", ".tif", ".tiff"):
            fixed = fixed.replace(f"textures\\", f"")
            fixed = fixed.replace(f"textures/", f"")
        if fixed != content:
            dest.write_text(fixed, encoding="utf-8")

    # Copy textures to work dir (flat, since we fixed MTL paths)
    if textures_dir.exists():
        for tex in textures_dir.iterdir():
            if tex.suffix.lower() in (".jpg", ".jpeg", ".png", ".bmp", ".tga", ".tif", ".tiff"):
                shutil.copy2(tex, work_dir / tex.name)

    return obj_file.name


def convert_model(blender_exe: str, obj_path: str, output_path: str, options: dict) -> dict:
    """Run Blender conversion and return result."""
    script = str(PROJECT_ROOT / "blender" / "convert.py")

    cmd = [
        blender_exe,
        "--background",
        "--python", script,
        "--", obj_path, output_path,
        json.dumps(options),
    ]

    timeout = settings.blender_timeout_ms / 1000
    print(f"  Running: blender --background --python convert.py -- ...")
    result = subprocess.run(cmd, capture_output=True, text=True,
                            encoding='utf-8', errors='replace',
                            timeout=timeout)

    # Parse stdout for result
    ok = False
    error = None
    stdout = result.stdout or ""
    for line in reversed(stdout.strip().split("\n")):
        line = line.strip()
        if not line:
            continue
        try:
            data = json.loads(line)
            if isinstance(data, dict) and "ok" in data:
                ok = data["ok"]
                error = data.get("error")
                break
        except (json.JSONDecodeError, TypeError):
            continue

    return {
        "ok": ok,
        "error": error,
        "returncode": result.returncode,
        "stdout_tail": result.stdout[-500:] if result.stdout else "",
        "stderr_tail": result.stderr[-500:] if result.stderr else "",
    }


def get_pipeline_options():
    """Build pipeline options dict matching current config."""
    return {
        "optimization": {
            "enabled": settings.pipeline_optimization_enabled,
            "mergeDistance": settings.pipeline_merge_distance,
            "decimateRatio": settings.pipeline_decimate_ratio,
            "removeLoose": settings.pipeline_remove_loose,
            "triangulate": settings.pipeline_triangulate,
        },
        "texture": {
            "enabled": settings.pipeline_texture_enabled,
            "maxSize": settings.pipeline_texture_max_size,
            "format": settings.pipeline_texture_format,
        },
        "draco": {
            "enabled": settings.pipeline_draco_enabled,
            "positionQuantization": settings.pipeline_draco_quantization_bits,
        },
        "collision": {
            "enabled": settings.pipeline_collision_enabled,
            "octreeDepth": settings.pipeline_collision_octree_depth,
            "decimateRatio": settings.pipeline_collision_decimate_ratio,
            "maxFaces": settings.pipeline_collision_max_faces,
            "maxTotalFaces": settings.pipeline_collision_max_total_faces,
        },
    }


async def main():
    blender_exe = find_blender()
    if not blender_exe:
        print("ERROR: Blender not found! Set BLENDER_PATH in .env")
        return 1

    print(f"Blender: {blender_exe}")
    print(f"Test models: {TEST_MODELS_DIR}")
    print(f"Output: {MODELS_OUTPUT_DIR}")
    print()

    model_dirs = sorted([d for d in TEST_MODELS_DIR.iterdir() if d.is_dir()])
    print(f"Found {len(model_dirs)} model directories")
    print("=" * 60)

    results = {}
    options = get_pipeline_options()

    for model_dir in model_dirs:
        model_name = model_dir.name
        print(f"\n[{model_name}]")

        with tempfile.TemporaryDirectory() as tmpdir:
            work_dir = Path(tmpdir)
            obj_filename = prepare_working_dir(model_dir, work_dir)

            if obj_filename is None:
                results[model_name] = {"status": "skipped", "reason": "No OBJ found"}
                continue

            obj_path = str(work_dir / obj_filename)
            output_path = str(MODELS_OUTPUT_DIR / f"{model_name}.glb")

            # Set collision output path
            collision_path = str(MODELS_OUTPUT_DIR / f"{model_name}_collision.glb")
            opts = json.loads(json.dumps(options))  # deep copy
            opts["collision"]["outputPath"] = collision_path

            result = convert_model(blender_exe, obj_path, output_path, opts)
            results[model_name] = result

            status = "PASS" if result["ok"] else "FAIL"
            file_size = os.path.getsize(output_path) if os.path.exists(output_path) else 0
            print(f"  {status}: ok={result['ok']}, output={file_size} bytes")

            if result.get("error"):
                print(f"  Error: {result['error'][:200]}")
            if result["stderr_tail"]:
                print(f"  Stderr: {result['stderr_tail'][:200]}")

    # Summary
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    passed = sum(1 for r in results.values() if r.get("ok"))
    failed = sum(1 for r in results.values() if r.get("status") != "skipped" and not r.get("ok"))
    skipped = sum(1 for r in results.values() if r.get("status") == "skipped")

    for name, result in results.items():
        if result.get("status") == "skipped":
            print(f"  SKIP: {name} — {result.get('reason', '?')}")
        elif result["ok"]:
            out_path = MODELS_OUTPUT_DIR / f"{name}.glb"
            size = os.path.getsize(out_path) if out_path.exists() else 0
            print(f"  PASS: {name} — {size / 1024:.1f} KB")
        else:
            print(f"  FAIL: {name} — {result.get('error', '?')[:100]}")

    print(f"\nTotal: {passed} passed, {failed} failed, {skipped} skipped")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
