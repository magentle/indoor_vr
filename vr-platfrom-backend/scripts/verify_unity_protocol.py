"""端到端验证 Unity 客户端与新协作协议的一致性。

不 mock 业务逻辑：直接复用生产代码的 ConnectionManager / WsHandler / protocol，
只把数据库换成临时 sqlite，避免污染项目的 MySQL 数据。

验证项：
  A. 鉴权 join（token + roomId + clientType=unity）能拿到 welcome / sync_full / presence_full
  B. create / drag_start / drag_update / drag_end / delete / ping 全部零 unknown_type
  C. 双客户端同房间：广播、sync_full 快照、家具软锁互斥
  D. 旧的伪协议 {"type":"op"} / {"type":"state"} 确实被拒（回归对照）
  E. 无鉴权访问 /ws 被拒（authentication_required）
  F. 根路径 / 已不再提供 WebSocket（旧 WebGL 通道退役）
  G. Unity 模型下载路径 /load_model 对 type=mtl 的实际行为
"""
from __future__ import annotations

import asyncio
import json
import socket
import sys
import tempfile
import time
import uuid
from pathlib import Path

# 允许从项目根目录直接执行：python scripts/verify_unity_protocol.py
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
import uvicorn
import websockets
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

import app.models  # noqa: F401  注册全部模型
from app.api.auth import router as auth_router
from app.api.model_loader import router as model_loader_router
from app.api.room import router as room_router
from app.database import Base, get_session
from app.config import PROJECT_ROOT
from app.models.account import Account
from app.models.room import Room
from app.models.scene import Scene
from app.websocket.handler import WsHandler
from app.websocket.manager import ConnectionManager

RESULTS: list[tuple[bool, str, str]] = []


def check(ok: bool, name: str, detail: str = "") -> None:
    RESULTS.append((bool(ok), name, detail))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  -> {detail}" if detail else ""))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def build_app(session_factory) -> FastAPI:
    """与 app/main.py 完全相同的 WS 装配方式。"""
    app = FastAPI()
    manager = ConnectionManager(session_factory)
    handler = WsHandler(manager, session_factory)
    app.state.ws_manager = manager

    app.router.add_websocket_route("/ws", handler.handle_client)

    app.include_router(model_loader_router)
    app.include_router(auth_router)
    app.include_router(room_router)

    async def _session():
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    return app


async def seed(session_factory, dummy_model: Path) -> tuple[str, str]:
    """建一个系统场景 + 一个公共房间，返回 (scene_id, room_id)。"""
    scene_id = f"scene-{uuid.uuid4().hex[:8]}"
    room_id = str(uuid.uuid4())
    async with session_factory() as s:
        s.add(
            Scene(
                id=scene_id,
                name="Verify Scene",
                original_filename="dummy.glb",
                file_path=str(dummy_model),
                status="completed",
                is_system=True,
            )
        )
        s.add(
            Room(
                id=room_id,
                name="Verify Room",
                scene_id=scene_id,
                is_active=True,
                is_system=False,
            )
        )
        s.add(
            Account(
                id=str(uuid.uuid4()),
                username=f"verify_{uuid.uuid4().hex[:6]}",
                email=f"verify_{uuid.uuid4().hex[:6]}@example.com",
                password_hash="x",
            )
        )
        await s.commit()
    return scene_id, room_id


async def recv_types(ws, want: set[str], timeout: float = 3.0) -> list[dict]:
    """收消息直到集齐 want 中所有 type，或超时。"""
    got: list[dict] = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        remaining = deadline - time.monotonic()
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=max(0.05, remaining))
        except asyncio.TimeoutError:
            break
        msg = json.loads(raw)
        got.append(msg)
        if want and want.issubset({m.get("type") for m in got}):
            break
    return got


async def drain(ws, seconds: float = 0.6) -> list[dict]:
    got: list[dict] = []
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=max(0.05, deadline - time.monotonic()))
        except asyncio.TimeoutError:
            break
        got.append(json.loads(raw))
    return got


# ---- Unity 客户端即将发送的精确 JSON（与 NetworkManager.cs 的匿名对象逐字段对应）----

def join_json(token: str, room_id: str) -> str:
    return json.dumps({"type": "join", "token": token, "roomId": room_id, "clientType": "unity"})


def create_json(object_id: str, prefab: str) -> str:
    return json.dumps({
        "type": "create_furniture",
        "payload": {
            "objectId": object_id,
            "prefab": prefab,
            "pos": {"x": 1.5, "y": 0.0, "z": -2.25},
            "rot": {"x": 0.0, "y": 0.3826834, "z": 0.0, "w": 0.9238795},
            "scale": {"x": 1.0, "y": 1.0, "z": 1.0},
        },
    })


def drag_start_json(object_id: str) -> str:
    return json.dumps({"type": "drag_start", "payload": {"objectId": object_id}})


def drag_update_json(object_id: str) -> str:
    return json.dumps({
        "type": "drag_update",
        "payload": {
            "objectId": object_id,
            "pos": {"x": 2.0, "y": 0.0, "z": -3.0},
            "rot": {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0},
            "scale": {"x": 1.0, "y": 1.0, "z": 1.0},
            "version": 1,
        },
    })


def drag_end_json(object_id: str) -> str:
    return json.dumps({"type": "drag_end", "payload": {"objectId": object_id}})


def delete_json(object_id: str) -> str:
    return json.dumps({"type": "delete_furniture", "payload": {"objectId": object_id}})


async def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="wsverify_"))
    # 放在项目根下并用相对路径，和真实 scene.file_path 的解析方式保持一致
    dummy = PROJECT_ROOT / "_wsverify_dummy.glb"
    dummy.write_bytes(b"glTF" + b"\x00" * 28)

    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp/'t.sqlite3'}", poolclass=NullPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    scene_id, room_id = await seed(session_factory, Path("_wsverify_dummy.glb"))
    app = build_app(session_factory)

    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.05)

    base_http = f"http://127.0.0.1:{port}"
    base_ws = f"ws://127.0.0.1:{port}"

    try:
        async with httpx.AsyncClient(base_url=base_http, timeout=10) as http:
            # ---------- 准备账号 ----------
            uname = f"unity_{uuid.uuid4().hex[:8]}"
            r = await http.post("/api/auth/register", json={
                "username": uname, "email": f"{uname}@example.com", "password": "verify123",
            })
            check(r.status_code == 201, "注册验证账号", f"HTTP {r.status_code}")
            token = r.json()["token"]

            r = await http.post("/api/auth/login", json={"identifier": uname, "password": "verify123"})
            check(r.status_code == 200 and bool(r.json().get("token")), "POST /api/auth/login 返回 token",
                  f"HTTP {r.status_code}")

            r = await http.get("/api/rooms", headers={"Authorization": f"Bearer {token}"})
            rooms = r.json().get("data", [])
            check(r.status_code == 200 and any(x["id"] == room_id for x in rooms),
                  "GET /api/rooms 可列出该公共房间", f"{len(rooms)} 个房间")

            print("\n--- A. 鉴权 join ---")
            async with websockets.connect(f"{base_ws}/ws") as a:
                await a.send(join_json(token, room_id))
                got = await recv_types(a, {"welcome", "sync_full", "presence_full"})
                types = [m["type"] for m in got]
                welcome = next((m for m in got if m["type"] == "welcome"), None)
                check(welcome is not None and welcome.get("roomId") == room_id,
                      "join 被接受并回到目标房间", f"types={types}")
                check(welcome is not None and isinstance(welcome.get("clientId"), str)
                      and len(welcome.get("clientId", "")) >= 32,
                      "welcome 下发服务端 UUID 作为 clientId",
                      f"clientId={welcome.get('clientId') if welcome else None}")
                check({"welcome", "sync_full", "presence_full"}.issubset(set(types)),
                      "收到 welcome + sync_full + presence_full", f"types={types}")

                print("\n--- B. 业务消息零 unknown_type ---")
                oid = f"obj-{uuid.uuid4().hex[:8]}"
                await a.send(create_json(oid, "JCI54556137885_obj"))
                created = await recv_types(a, {"create_furniture"})
                check(any(m["type"] == "create_furniture" for m in created),
                      "create_furniture 被接受并广播回来",
                      f"types={[m['type'] for m in created]}")

                await a.send(drag_start_json(oid))
                locked = await recv_types(a, {"furniture_locked"})
                check(any(m["type"] == "furniture_locked" for m in locked),
                      "drag_start 抢锁成功", f"types={[m['type'] for m in locked]}")

                await a.send(drag_update_json(oid))
                upd = await recv_types(a, {"drag_update"})
                check(any(m["type"] == "drag_update" for m in upd),
                      "drag_update 被接受并广播", f"types={[m['type'] for m in upd]}")
                p = next((m.get("payload") for m in upd if m["type"] == "drag_update"), None)
                check(p is not None and abs(p["pos"]["x"] - 2.0) < 1e-6 and p["pos"]["y"] == 0.0,
                      "服务端落库为权威 pos（y 归零）", f"payload={p}")

                await a.send(drag_end_json(oid))
                un = await recv_types(a, {"furniture_unlocked"})
                check(any(m["type"] == "furniture_unlocked" for m in un),
                      "drag_end 释放锁", f"types={[m['type'] for m in un]}")

                await a.send(json.dumps({"type": "ping"}))
                pong = await recv_types(a, {"pong"})
                check(any(m["type"] == "pong" for m in pong), "ping → pong")

                residual = await drain(a, 0.5)
                bad = [m for m in residual if m.get("type") == "error"]
                check(not bad, "以上消息未触发任何 error", f"errors={bad}")

                print("\n--- C. 双客户端同房间 ---")
                async with websockets.connect(f"{base_ws}/ws") as b:
                    await b.send(join_json(token, room_id))
                    bgot = await recv_types(b, {"welcome", "sync_full", "presence_full"})
                    b_sync = next((m for m in bgot if m["type"] == "sync_full"), None)
                    check(b_sync is not None and len(b_sync.get("state", [])) == 1,
                          "第二个客户端 sync_full 含房间既有家具", f"state={len(b_sync.get('state', [])) if b_sync else None}")

                    # A 也应收到 B 上线
                    a_online = await recv_types(a, {"user_online"})
                    check(any(m["type"] == "user_online" for m in a_online),
                          "同房间用户上线广播", f"types={[m['type'] for m in a_online]}")

                    # A 抢锁后 B 抢同一件家具应被拒
                    await a.send(drag_start_json(oid))
                    await recv_types(a, {"furniture_locked"})
                    bgot_lock = await recv_types(b, {"furniture_locked"})
                    check(any(m["type"] == "furniture_locked" for m in bgot_lock),
                          "家具锁广播到同房间其他客户端")
                    await b.send(drag_start_json(oid))
                    b_err = await recv_types(b, {"error"})
                    check(any(m.get("code") == "furniture_locked" for m in b_err),
                          "他人持锁时 drag_start 被拒（furniture_locked）",
                          f"errors={[m.get('code') for m in b_err]}")
                    await a.send(drag_end_json(oid))
                    await recv_types(a, {"furniture_unlocked"})
                    await recv_types(b, {"furniture_unlocked"})

                    # 删除广播
                    await a.send(delete_json(oid))
                    b_del = await recv_types(b, {"delete_furniture"})
                    check(any(m["type"] == "delete_furniture" for m in b_del), "删除广播到同房间")

                print("\n--- D. 旧伪协议应被拒绝（回归对照）---")
                async with websockets.connect(f"{base_ws}/ws") as c:
                    await c.send(join_json(token, room_id))
                    await recv_types(c, {"welcome"})
                    await c.send(json.dumps({"type": "op", "op": "create", "targetId": "x",
                                             "from": "c1", "ts": 1, "seq": 1}))
                    got = await recv_types(c, {"error"})
                    check(any(m.get("code") == "unknown_type" for m in got),
                          'NetSyncClient 旧协议 {"type":"op"} 被判 unknown_type',
                          f"codes={[m.get('code') for m in got]}")
                    await c.send(json.dumps({"type": "state", "targetId": "x", "from": "c1",
                                             "pos": [0, 0, 0], "rot": [0, 0, 0, 1], "ts": 1, "seq": 2}))
                    got = await recv_types(c, {"error"})
                    check(any(m.get("code") == "unknown_type" for m in got),
                          'NetSyncClient 旧协议 {"type":"state"} 被判 unknown_type',
                          f"codes={[m.get('code') for m in got]}")

            print("\n--- E. 无鉴权访问 /ws ---")
            async with websockets.connect(f"{base_ws}/ws") as e:
                await e.send(json.dumps({"type": "join"}))
                got = await recv_types(e, {"error"})
                check(any(m.get("code") == "authentication_required" for m in got),
                      "裸 join 访问 /ws 被拒", f"codes={[m.get('code') for m in got]}")

            print("\n--- F. 根路径已不再提供 WebSocket（旧 WebGL 通道退役）---")
            try:
                async with websockets.connect(base_ws) as f:
                    await f.send(json.dumps({"type": "join"}))
                    got = await recv_types(f, {"welcome"})
                    check(False, "根路径 WS 应已下线，却仍接受了 join",
                          f"got={[m.get('type') for m in got]}")
            except Exception as exc:  # noqa: BLE001 — 任何握手失败都算下线
                check(True, "根路径 WS 已下线（握手被拒）", type(exc).__name__)

            print("\n--- G. Unity 模型下载路径 ---")
            async with httpx.AsyncClient(base_url=base_http, timeout=10) as http:
                r = await http.post("/load_model", json={"id": scene_id, "type": "model"})
                check(r.status_code == 200, "POST /load_model type=model 可取到资源", f"HTTP {r.status_code}")
                r = await http.post("/load_model", json={"id": scene_id, "type": "mtl"})
                check(r.status_code == 404,
                      "POST /load_model type=mtl 返回 404（ObjLoaderManager 同时请求 model+mtl）",
                      f"HTTP {r.status_code} body={r.text[:80]}")

    finally:
        server.should_exit = True
        await task
        await engine.dispose()
        if dummy.is_file():
            dummy.unlink()

    passed = sum(1 for ok, _, _ in RESULTS if ok)
    total = len(RESULTS)
    print("\n" + "=" * 68)
    print(f"结果：{passed}/{total} 通过")
    for ok, name, detail in RESULTS:
        if not ok:
            print(f"  未通过: {name}  {detail}")
    print("=" * 68)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
