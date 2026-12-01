"""Explicit opt-in acceptance against an isolated HTTP deployment, never production.

seed creates a test account, room, layout and uploaded cube; check verifies
the same data after app/db recreation. State is private and must stay ignored.
"""
import argparse
import asyncio
import json
from pathlib import Path
import secrets
import time
import urllib.request
import uuid


async def check_websocket(base, token, room):
    import websockets
    url = base.replace("http://", "ws://", 1) + "/ws"
    async def receive(ws, kind):
        for _ in range(12):
            message = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
            if message["type"] == kind:
                return message
        raise AssertionError("Missing " + kind)
    async with websockets.connect(url, proxy=None) as web, websockets.connect(url, proxy=None) as vr:
        for ws, kind in ((web, "web"), (vr, "unity")):
            await ws.send(json.dumps({"type": "join", "token": token, "roomId": room, "clientType": kind}))
            await receive(ws, "welcome")
            await receive(ws, "sync_full")
            await receive(ws, "presence_full")
        await web.send(json.dumps({"type": "player_pose", "pose": {
            "head": {"pos": {"x": 0, "y": 1.6, "z": 0},
                     "rot": {"x": 0, "y": 0, "z": 0, "w": 1}}, "left": None, "right": None}}))
        assert (await receive(vr, "player_pose"))["clientType"] == "web"
    print("PASS: real container Web/Unity WebSocket join, snapshots and pose relay")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("seed", "check"))
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--allow-test-writes", action="store_true", required=True)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    if not base.startswith(("http://127.0.0.1:", "http://localhost:")):
        raise RuntimeError("Use an explicitly isolated loopback deployment")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    token = ""
    def request(path, body=None, method=None, content_type="application/json"):
        headers = {"Authorization": "Bearer " + token} if token else {}
        if body is not None:
            headers["Content-Type"] = content_type
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
        req = urllib.request.Request(base + path, body, headers, method=method)
        with opener.open(req, timeout=30) as response:
            data = response.read()
            if "json" in response.headers.get("Content-Type", ""):
                return json.loads(data)
            return data
    assert request("/api/ready")["status"] == "ready"
    assert b"<html" in request("/planner/").lower()
    if args.phase == "seed":
        if args.state.exists():
            raise RuntimeError("State already exists; refusing to overwrite")
        name = "deploy_" + uuid.uuid4().hex[:10]
        result = request("/api/auth/register", {
            "username": name, "email": name + "@example.test", "password": secrets.token_urlsafe(24)})
        token = result["token"]
        room = request("/api/rooms", {"name": "Deployment acceptance", "scene_id": "demo-Hotel_suite"})
        layout = request("/api/rooms/" + room["id"] + "/layouts", {"name": "Persistence acceptance"})
        boundary = uuid.uuid4().hex
        obj = (b"o Cube\nv 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\n"
               b"v 0 0 1\nv 1 0 1\nv 1 1 1\nv 0 1 1\n"
               b"f 1 4 3 2\nf 5 6 7 8\nf 1 2 6 5\nf 4 8 7 3\nf 1 5 8 4\nf 2 3 7 6\n")
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"acceptance.obj\"\r\nContent-Type: application/octet-stream\r\n\r\n".encode()
                + obj + f"\r\n--{boundary}--\r\n".encode())
        uploaded = request("/api/upload", body, content_type="multipart/form-data; boundary=" + boundary)
        state = {"token": token, "room": room["id"], "layout": layout["id"], "scene": uploaded["id"]}
        for _ in range(120):
            status = request("/api/scene/" + state["scene"] + "/status")
            if status["status"] == "failed":
                raise RuntimeError("Conversion failed: " + str(status))
            if status["status"] == "completed":
                break
            time.sleep(1)
        else:
            raise RuntimeError("Conversion did not finish in 120 seconds")
        model = request("/load_model", {"id": state["scene"], "type": "model"})
        assert model[:4] == b"glTF"
        state["model_bytes"] = len(model)
        collision = request("/load_model", {"id": state["scene"], "type": "collision"})
        assert collision[:4] == b"glTF"
        state["collision_bytes"] = len(collision)
        with args.state.open("x", encoding="utf-8") as stream:
            json.dump(state, stream)
        print("PASS: fresh DB auth, example room, layout, OBJ upload, Blender GLB and V-HACD collision")
    else:
        state = json.loads(args.state.read_text(encoding="utf-8"))
        token = state["token"]
        assert request("/api/rooms/" + state["room"])["id"] == state["room"]
        layouts = request("/api/rooms/" + state["room"] + "/layouts")
        assert state["layout"] in {item["id"] for item in layouts["data"]}
        model = request("/load_model", {"id": state["scene"], "type": "model"})
        assert model[:4] == b"glTF" and len(model) == state["model_bytes"]
        collision = request("/load_model", {"id": state["scene"], "type": "collision"})
        assert len(collision) == state["collision_bytes"] and collision[:4] == b"glTF"
        print("PASS: room, layout, session and uploaded GLB survived container recreation/update")
    asyncio.run(check_websocket(base, token, state["room"]))


if __name__ == "__main__":
    main()
