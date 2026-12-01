"""End-to-end test: Upload all JEH5455799566_obj models via API and verify conversion.

Creates ZIP archives from source+textures, uploads them, polls for completion,
and downloads the resulting GLB to verify correctness.
"""
import asyncio
import json
import os
import sys
import tempfile
import time
import traceback
import zipfile
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEST_MODELS_DIR = PROJECT_ROOT / "test_models" / "JEH5455799566_obj"
BASE_URL = "http://localhost:15005"


def create_model_zip(model_dir: Path, zip_path: str):
    """Create a ZIP archive from a model directory (source/ + textures/).

    Packs files in a flat structure (no subdirs) so the API's ZIP extraction
    finds source files at the top level.
    """
    source_dir = model_dir / "source"
    textures_dir = model_dir / "textures"

    if not source_dir.exists():
        print(f"  SKIP: No source/ in {model_dir.name}")
        return None

    obj_files = list(source_dir.glob("*.obj"))
    if not obj_files:
        print(f"  SKIP: No .obj in {source_dir}")
        return None

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        # Add OBJ and MTL files
        for f in source_dir.iterdir():
            if f.is_file():
                zf.write(f, f.name)

        # Add texture files
        if textures_dir.exists():
            for f in textures_dir.iterdir():
                if f.is_file() and f.suffix.lower() in (
                    ".jpg", ".jpeg", ".png", ".bmp", ".tga", ".tif", ".tiff"
                ):
                    zf.write(f, f.name)

    size_kb = os.path.getsize(zip_path) / 1024
    print(f"  Created ZIP: {size_kb:.1f} KB")
    return obj_files[0].stem


async def upload_and_convert(
    client: httpx.AsyncClient,
    token: str,
    zip_path: str,
    model_name: str,
    timeout: int = 600,
) -> dict:
    """Upload a ZIP file via the API and wait for conversion to complete."""
    with open(zip_path, "rb") as f:
        files = {"file": (f"{model_name}.zip", f, "application/zip")}
        headers = {"Authorization": f"Bearer {token}"}
        data = {"name": model_name}

        resp = await client.post(
            f"{BASE_URL}/api/upload",
            files=files,
            data=data,
            headers=headers,
            timeout=300,
        )

    if resp.status_code != 201:
        return {"status": "upload_failed", "error": resp.text, "http_status": resp.status_code}

    scene = resp.json()
    scene_id = scene["id"]
    print(f"  Uploaded: scene_id={scene_id}, status={scene['status']}")

    # Poll for completion
    start = time.time()
    while time.time() - start < timeout:
        await asyncio.sleep(2)
        headers = {"Authorization": f"Bearer {token}"}
        resp = await client.get(
            f"{BASE_URL}/api/scene/{scene_id}/status",
            headers=headers,
            timeout=15,
        )
        if resp.status_code != 200:
            return {"status": "poll_failed", "error": resp.text, "scene_id": scene_id}

        data = resp.json()
        status = data["status"]
        if status == "completed":
            elapsed = time.time() - start
            print(f"  Completed in {elapsed:.1f}s")
            break
        elif status == "failed":
            return {
                "status": "conversion_failed",
                "error": data.get("metadata", {}).get("error", "unknown"),
                "scene_id": scene_id,
            }
        else:
            print(f"  Status: {status} ({time.time() - start:.0f}s)")

    # Download the GLB model
    resp = await client.post(
        f"{BASE_URL}/load_model",
        json={"id": scene_id, "type": "model"},
        timeout=300,
    )
    if resp.status_code != 200 or not resp.content:
        return {"status": "download_failed", "error": f"HTTP {resp.status_code}", "scene_id": scene_id}

    glb_size = len(resp.content)
    if glb_size < 100:
        return {"status": "invalid_glb", "error": f"GLB too small: {glb_size} bytes", "scene_id": scene_id}

    # Verify GLB magic header
    if resp.content[:4] != b"glTF":
        return {"status": "invalid_glb", "error": "Missing glTF magic header", "scene_id": scene_id}

    # Save the GLB for inspection
    output_dir = PROJECT_ROOT / "test_output"
    os.makedirs(output_dir, exist_ok=True)
    glb_path = output_dir / f"{scene_id}.glb"
    glb_path.write_bytes(resp.content)

    return {
        "status": "completed",
        "scene_id": scene_id,
        "glb_size": glb_size,
        "glb_size_mb": glb_size / (1024 * 1024),
        "output": str(glb_path),
    }


async def main():
    print("=" * 60)
    print("End-to-End ZIP Upload + Convert Test")
    print("=" * 60)

    # Check server
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(f"{BASE_URL}/api/health", timeout=5)
            health = resp.json()
            print(f"Server: OK (uptime={health.get('uptime', '?')}s)")
        except Exception as e:
            print(f"ERROR: Server not reachable at {BASE_URL}: {e}")
            return 1

        # Login / register
        resp = await client.post(
            f"{BASE_URL}/api/auth/register",
            json={"username": "batchtest", "email": "batch@test.com", "password": "test123456"},
        )
        if resp.status_code == 409:
            resp = await client.post(
                f"{BASE_URL}/api/auth/login",
                json={"username": "batchtest", "password": "test123456"},
            )
        token = resp.json()["token"]
        print(f"Auth: OK (token={token[:20]}...)")

        model_dirs = sorted([d for d in TEST_MODELS_DIR.iterdir() if d.is_dir()])
        print(f"\nModels to test: {len(model_dirs)}")
        print("-" * 60)

        results = {}
        for model_dir in model_dirs:
            model_name = model_dir.name
            print(f"\n[{model_name}]")

            with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
                zip_path = tmp.name

            try:
                stem = create_model_zip(model_dir, zip_path)
                if stem is None:
                    results[model_name] = {"status": "skipped", "reason": "No source files"}
                    continue

                result = await upload_and_convert(client, token, zip_path, model_name)
                results[model_name] = result

                if result["status"] == "completed":
                    print(f"  PASS: {result['glb_size_mb']:.1f} MB → {result['output']}")
                else:
                    print(f"  FAIL: {result['status']} — {result.get('error', '?')[:150]}")
            except Exception as e:
                results[model_name] = {"status": "error", "error": str(e) or repr(e)}
                print(f"  ERROR: {e}")
                traceback.print_exc()
            finally:
                try:
                    os.unlink(zip_path)
                except OSError:
                    pass

        # Summary
        print("\n" + "=" * 60)
        print("SUMMARY")
        print("=" * 60)
        passed = sum(1 for r in results.values() if r.get("status") == "completed")
        failed = sum(1 for r in results.values() if r.get("status") not in ("completed", "skipped"))
        skipped = sum(1 for r in results.values() if r.get("status") == "skipped")

        for name, result in results.items():
            if result.get("status") == "skipped":
                print(f"  SKIP: {name} — {result.get('reason', '?')}")
            elif result["status"] == "completed":
                print(f"  PASS: {name} — {result['glb_size_mb']:.1f} MB")
            else:
                print(f"  FAIL: {name} — {result['status']}: {result.get('error', '?')[:100]}")

        print(f"\nTotal: {passed}/{len(model_dirs)} passed, {failed} failed, {skipped} skipped")
        return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
