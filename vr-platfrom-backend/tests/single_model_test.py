"""Single model test — safe, one conversion at a time, just JEH5455799566 variant 1."""
import asyncio
import json
import os
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEST_MODELS_DIR = PROJECT_ROOT / "test_models" / "JEH5455799566_obj"
BASE_URL = "http://localhost:15005"


def create_model_zip(model_dir: Path, zip_path: str):
    source_dir = model_dir / "source"
    textures_dir = model_dir / "textures"
    if not source_dir.exists():
        return None
    obj_files = list(source_dir.glob("*.obj"))
    if not obj_files:
        return None
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in source_dir.iterdir():
            if f.is_file():
                zf.write(f, f.name)
        if textures_dir.exists():
            for f in textures_dir.iterdir():
                if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png", ".bmp", ".tga", ".tif", ".tiff"):
                    zf.write(f, f.name)
    size_kb = os.path.getsize(zip_path) / 1024
    print(f"  ZIP: {size_kb:.1f} KB")
    return obj_files[0].stem


async def main():
    print("=" * 60)
    print("Single Model Test — JEH5455799566_obj (1st variant only)")
    print("=" * 60)

    # Find first model dir
    model_dirs = sorted([d for d in TEST_MODELS_DIR.iterdir() if d.is_dir()])
    if not model_dirs:
        print("ERROR: No model subdirs found in JEH5455799566_obj")
        return 1
    model_dir = model_dirs[0]
    model_name = model_dir.name
    print(f"Model: {model_name}")

    async with httpx.AsyncClient() as client:
        # Check server
        resp = await client.get(f"{BASE_URL}/api/health", timeout=5)
        health = resp.json()
        print(f"Server OK (uptime={health['uptime']:.0f}s)")

        # Auth
        test_user = f"singletest_{int(time.time())}"
        resp = await client.post(
            f"{BASE_URL}/api/auth/register",
            json={"username": test_user, "email": f"{test_user}@test.com", "password": "test123456"},
        )
        if resp.status_code == 409:
            resp = await client.post(
                f"{BASE_URL}/api/auth/login",
                json={"username": "singletest", "password": "test123456"},
            )
        token = resp.json()["token"]
        print(f"Auth OK")

        # Create ZIP
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
            zip_path = tmp.name

        try:
            stem = create_model_zip(model_dir, zip_path)
            if stem is None:
                print("ERROR: No source files")
                return 1

            # Upload
            with open(zip_path, "rb") as f:
                files = {"file": (f"{model_name}.zip", f, "application/zip")}
                headers = {"Authorization": f"Bearer {token}"}
                resp = await client.post(
                    f"{BASE_URL}/api/upload", files=files, data={"name": model_name},
                    headers=headers, timeout=300,
                )

            if resp.status_code != 201:
                print(f"Upload FAILED: HTTP {resp.status_code}\n{resp.text}")
                return 1

            scene = resp.json()
            scene_id = scene["id"]
            print(f"Uploaded: scene_id={scene_id}")

            # Check queue status
            resp = await client.get(f"{BASE_URL}/api/health", timeout=5)
            print(f"Health: {resp.json()}")

            # Poll for completion
            start = time.time()
            while time.time() - start < 600:
                await asyncio.sleep(3)
                headers = {"Authorization": f"Bearer {token}"}
                resp = await client.get(
                    f"{BASE_URL}/api/scene/{scene_id}/status", headers=headers, timeout=30,
                )
                if resp.status_code != 200:
                    print(f"Poll error: HTTP {resp.status_code}")
                    continue
                data = resp.json()
                status = data["status"]
                elapsed = time.time() - start
                if status == "completed":
                    print(f"Conversion OK in {elapsed:.0f}s!")
                    break
                elif status == "failed":
                    md = data.get("metadata", {})
                    err = md.get("error", "unknown") if isinstance(md, dict) else str(md)[:200]
                    print(f"Conversion FAILED: {err}")
                    return 1
                else:
                    print(f"  [{elapsed:.0f}s] {status}")

            # Download model GLB
            resp = await client.post(
                f"{BASE_URL}/load_model", json={"id": scene_id, "type": "model"}, timeout=300,
            )
            if resp.status_code != 200:
                print(f"Download model FAILED: HTTP {resp.status_code}")
                return 1

            glb_size = len(resp.content)
            is_gltf = resp.content[:4] == b"glTF"
            print(f"Model GLB: {glb_size / 1024:.0f} KB, glTF magic={'OK' if is_gltf else 'FAIL'}")

            # Download collision GLB
            resp = await client.post(
                f"{BASE_URL}/load_model", json={"id": scene_id, "type": "collision"}, timeout=300,
            )
            col_size = len(resp.content)
            is_gltf_col = resp.content[:4] == b"glTF"
            print(f"Collision GLB: {col_size / 1024:.0f} KB, glTF magic={'OK' if is_gltf_col else 'FAIL'}")

            # Save for inspection
            out_dir = PROJECT_ROOT / "test_output"
            os.makedirs(out_dir, exist_ok=True)
            (out_dir / f"{scene_id}_model.glb").write_bytes(resp.content)

            # Get scene details
            headers = {"Authorization": f"Bearer {token}"}
            resp = await client.get(f"{BASE_URL}/api/scene/{scene_id}", headers=headers, timeout=10)
            scene_data = resp.json()
            print(f"Scene details:")
            print(f"  name: {scene_data.get('name')}")
            print(f"  status: {scene_data.get('status')}")
            print(f"  modelPath: {scene_data.get('modelPath')}")
            print(f"  collisionPath: {scene_data.get('collisionPath')}")

            result = "PASS" if (is_gltf and glb_size > 1000) else "FAIL"
            print(f"\n{'='*60}")
            print(f"Result: {result}")
            return 0 if result == "PASS" else 1

        finally:
            try:
                os.unlink(zip_path)
            except OSError:
                pass


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
