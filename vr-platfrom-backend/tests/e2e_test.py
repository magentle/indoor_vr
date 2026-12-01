"""End-to-end tests for VR Platform Backend — API + WebSocket + Upload."""
import asyncio
import json
import time
import httpx
import websockets

BASE = "http://localhost:15005"
WS = "ws://localhost:15005"


async def test_health():
    async with httpx.AsyncClient() as c:
        r = await c.get(f"{BASE}/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"
        print(f"  [PASS] Health: {r.json()['status']}")


async def test_auth():
    async with httpx.AsyncClient() as c:
        # Login
        r = await c.post(f"{BASE}/api/auth/login", json={
            "username": "testuser_e2e",
            "password": "test123456",
        })
        assert r.status_code == 200
        token = r.json()["token"]
        user = r.json()["user"]
        print(f"  [PASS] Login: {user['username']}")

        # Me
        r = await c.get(f"{BASE}/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        print(f"  [PASS] Me: {r.json()['user']['username']}")
        return token


async def test_scenes(token):
    async with httpx.AsyncClient() as c:
        r = await c.get(f"{BASE}/api/scenes", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        scenes = r.json()
        print(f"  [PASS] Scenes: {len(scenes)} scene(s)")
        return scenes


async def test_furniture_list():
    async with httpx.AsyncClient() as c:
        r = await c.get(f"{BASE}/api/furniture/list?page=1&page_size=10")
        assert r.status_code == 200
        data = r.json()
        print(f"  [PASS] Furniture list: {data['total']} items, page {data['page']}")


async def test_load_model(scene_id):
    async with httpx.AsyncClient() as c:
        r = await c.post(f"{BASE}/load_model", json={"id": scene_id, "type": "model"})
        if r.status_code == 200:
            print(f"  [PASS] Load model: {len(r.content)} bytes")
        else:
            print(f"  [INFO] Load model: HTTP {r.status_code} — {r.json().get('detail', '')}")


async def test_upload(token):
    async with httpx.AsyncClient(timeout=30.0) as c:
        with open("uploads/5dffa94d-2610-4296-8b6e-228a2f4fef0f_test_cube.obj", "rb") as f:
            r = await c.post(
                f"{BASE}/api/upload",
                headers={"Authorization": f"Bearer {token}"},
                files={"file": ("test_cube.obj", f, "application/octet-stream")},
                data={"name": "e2e_python_test"},
            )
        if r.status_code == 201:
            scene = r.json()
            print(f"  [PASS] Upload: {scene['id']} — status={scene['status']}")
            return scene
        else:
            print(f"  [FAIL] Upload: HTTP {r.status_code} — {r.text[:200]}")
            return None


async def test_websocket():
    async with websockets.connect(WS) as ws:
        # Join → expect welcome first, then sync_full, then user_online
        await ws.send(json.dumps({"type": "join"}))
        msg = json.loads(await ws.recv())
        assert msg["type"] == "welcome", f"Expected welcome, got {msg['type']}"
        client_id = msg["userId"]
        print(f"  [PASS] WS join → welcome: {client_id}")

        # Sync_full (after welcome, before user_online)
        msg = json.loads(await ws.recv())
        if msg["type"] == "sync_full":
            print(f"  [PASS] WS sync_full: {len(msg['state'])} furniture items (flat fields)")
            # Also consume user_online
            msg = json.loads(await ws.recv())
        if msg["type"] == "user_online":
            print(f"  [PASS] WS user_online: from={msg.get('from', '?')}")
        else:
            print(f"  [INFO] WS unexpected after sync_full: {msg['type']}")

        # Ping
        await ws.send(json.dumps({"type": "ping"}))
        msg = json.loads(await ws.recv())
        assert msg["type"] == "pong", f"Expected pong, got {msg['type']}"
        print(f"  [PASS] WS ping → pong: {msg.get('ts', '?')}")

        # Create furniture (uses nested payload format)
        ts = int(time.time())
        await ws.send(json.dumps({
            "type": "create_furniture",
            "payload": {
                "objectId": f"e2e_test_{ts}",
                "prefab": "TestCube",
                "pos": {"x": 1.0, "y": 2.0, "z": 3.0},
                "rot": {"x": 0, "y": 0, "z": 0, "w": 1},
                "scale": {"x": 1, "y": 1, "z": 1},
            },
        }))
        msg = json.loads(await ws.recv())
        assert msg["type"] == "create_furniture", f"Expected create_furniture, got {msg['type']}"
        obj_id = msg["payload"]["objectId"]
        print(f"  [PASS] WS create_furniture: {obj_id}")

        # Drag update
        await ws.send(json.dumps({
            "type": "drag_update",
            "payload": {
                "objectId": obj_id,
                "pos": {"x": 10.0, "y": 20.0, "z": 30.0},
                "rot": {"x": 0, "y": 0, "z": 0, "w": 1},
                "scale": {"x": 1, "y": 1, "z": 1},
                "version": 1,
            },
        }))
        await asyncio.sleep(0.15)  # Wait for 100ms batch flush
        msg = json.loads(await ws.recv())
        assert msg["type"] == "drag_update", f"Expected drag_update, got {msg['type']}"
        print(f"  [PASS] WS drag_update: version={msg['payload']['version']}")

        # Delete furniture
        await ws.send(json.dumps({
            "type": "delete_furniture",
            "payload": {"objectId": obj_id},
        }))
        msg = json.loads(await ws.recv())
        assert msg["type"] == "delete_furniture", f"Expected delete_furniture, got {msg['type']}"
        print(f"  [PASS] WS delete_furniture: {msg['payload']['objectId']}")

        return client_id


async def main():
    print("=" * 50)
    print("E2E Test Suite — VR Platform Backend")
    print("=" * 50)

    # HTTP API tests
    print("\n[HTTP API Tests]")
    await test_health()
    token = await test_auth()
    scenes = await test_scenes(token)
    await test_furniture_list()

    if scenes:
        await test_load_model(scenes[0]["id"])

    # Upload test
    print("\n[Upload Test]")
    scene = await test_upload(token)

    # WebSocket tests
    print("\n[WebSocket Tests]")
    await test_websocket()

    print("\n" + "=" * 50)
    print("All tests completed!")
    print("=" * 50)


if __name__ == "__main__":
    asyncio.run(main())
