"""Web / VR 协作端到端验证：真实服务 + 真实协议客户端。

不 mock 任何业务逻辑：直接复用生产代码的 ConnectionManager / WsHandler /
protocol / poses，只把数据库换成临时 sqlite，避免污染项目的 MySQL 数据。

两个客户端方言严格照抄真实实现：
  * web   —— planner/src/api/collab.ts + src/hooks/useCollabSync.ts
             （顶层字段，无 payload 包裹；加入前把 Web 坐标镜像成 Unity 坐标）
  * unity —— SmartLayout/Assets/Scripts/NetworkManager.cs
             （顶层字段，objectId/prefab/pos/rot/scale/version）

覆盖三组配对：
  I.   Web  ↔ Web
  II.  Web  ↔ VR
  III. VR   ↔ VR

外加：坐标往返一致性、位姿中继与 15Hz 节流、断线清理、快照持久化、
      鉴权拒绝（无 token / 非法 clientType / 未知房间）。

用法（项目根目录下）：
    python scripts/verify_collab_e2e.py
退出码 0 表示全部通过。
"""
from __future__ import annotations

import asyncio
import json
import math
import socket
import sys
import tempfile
import time
import uuid
from pathlib import Path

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
from app.models.account import Account
from app.models.room import Room
from app.models.scene import Scene
from app.websocket.handler import WsHandler
from app.websocket.manager import ConnectionManager

RESULTS: list[tuple[bool, str, str]] = []


def check(ok: bool, name: str, detail: str = "") -> None:
    RESULTS.append((bool(ok), name, detail))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  -> {detail}" if detail else ""))


def section(title: str) -> None:
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def build_app(session_factory, planner_dir: Path | None = None) -> FastAPI:
    """与 app/main.py 完全相同的装配方式。"""
    app = FastAPI()
    manager = ConnectionManager(session_factory)
    handler = WsHandler(manager, session_factory)
    app.state.ws_manager = manager

    app.router.add_websocket_route("/ws", handler.handle_client)

    app.include_router(model_loader_router)
    app.include_router(auth_router)
    app.include_router(room_router)

    if planner_dir is not None and planner_dir.is_dir():
        from fastapi.staticfiles import StaticFiles

        app.mount("/planner", StaticFiles(directory=str(planner_dir), html=True), name="planner")

    async def _session():
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    return app


# ======================================================================
# 坐标系换算：与 useCollabSync.ts 的 webTransform / serverToPlaced 逐行对应
# ======================================================================

def _quat_from_euler_xyz(x: float, y: float, z: float) -> tuple[float, float, float, float]:
    """THREE.Euler(x, y, z, 'XYZ') -> quaternion。"""
    cx, sx = math.cos(x / 2), math.sin(x / 2)
    cy, sy = math.cos(y / 2), math.sin(y / 2)
    cz, sz = math.cos(z / 2), math.sin(z / 2)
    return (
        sx * cy * cz + cx * sy * sz,
        cx * sy * cz - sx * cy * sz,
        cx * cy * sz + sx * sy * cz,
        cx * cy * cz - sx * sy * sz,
    )


def web_transform(position: dict, rotation: dict) -> dict:
    """useCollabSync.ts: webTransform()"""
    qx, qy, qz, qw = _quat_from_euler_xyz(rotation["x"], rotation["y"], rotation["z"])
    return {
        "pos": {"x": -position["x"], "y": 0, "z": position["z"]},
        "rot": {"x": qx, "y": -qy, "z": -qz, "w": qw},
    }


def server_to_placed(item: dict) -> dict:
    """useCollabSync.ts: serverToPlaced() —— 取回 Web 视口下的位置。"""
    pos, rot = item["pos"], item["rot"]
    # 四元数 (x, -y, -z, w) 的等价 yaw，用于回推 XYZ 欧拉角
    qx, qy, qz, qw = rot["x"], -rot["y"], -rot["z"], rot["w"]
    # 纯 Y 轴旋转时可由四元数直接还原 yaw
    yaw = math.atan2(2 * (qw * qy + qx * qz), 1 - 2 * (qy * qy + qz * qz))
    return {"position": [-pos["x"], 0, pos["z"]], "yaw": yaw}


# ======================================================================
# 客户端
# ======================================================================

class Peer:
    """一个真实协议客户端。kind 决定方言：'web' 或 'unity'。"""

    def __init__(self, ws, kind: str, name: str):
        self.ws = ws
        self.kind = kind
        self.name = name
        self.client_id: str | None = None
        self.presence: list[dict] = []
        self.furniture: dict[str, dict] = {}
        self.poses: dict[str, dict] = {}

    # ---- 发送 ----------------------------------------------------
    async def send(self, message: dict) -> None:
        await self.ws.send(json.dumps(message))

    async def join(self, token: str, room_id: str) -> list[dict]:
        # collab.ts / NetworkManager.cs 发出的 join 报文
        await self.send({
            "type": "join",
            "token": token,
            "roomId": room_id,
            "clientType": self.kind,
        })
        got = await self.wait_for({"welcome", "sync_full", "presence_full"})
        self.absorb(got)
        return got

    async def create_furniture(self, object_id: str, prefab: str,
                               pos: dict, rot: dict, web_space: bool) -> None:
        """web_space=True 时按 Web 视口坐标发出（内部做 webTransform）。"""
        if web_space:
            t = web_transform(pos, rot)
        else:
            t = {"pos": {"x": pos["x"], "y": 0.0, "z": pos["z"]},
                 "rot": {"x": rot["x"], "y": rot["y"], "z": rot["z"], "w": rot["w"]}}
        # 两个真实客户端都是顶层字段（无 payload 包裹）
        await self.send({
            "type": "create_furniture",
            "objectId": object_id,
            "prefab": prefab,
            "pos": t["pos"],
            "rot": t["rot"],
            "scale": {"x": 1.0, "y": 1.0, "z": 1.0},
        })

    async def drag_start(self, object_id: str) -> None:
        await self.send({"type": "drag_start", "objectId": object_id})

    async def drag_update(self, object_id: str, pos: dict, rot: dict,
                          web_space: bool, version: int = 1) -> None:
        if web_space:
            t = web_transform(pos, rot)
        else:
            t = {"pos": {"x": pos["x"], "y": 0.0, "z": pos["z"]},
                 "rot": {"x": rot["x"], "y": rot["y"], "z": rot["z"], "w": rot["w"]}}
        body = {
            "type": "drag_update",
            "objectId": object_id,
            "pos": t["pos"],
            "rot": t["rot"],
            "scale": {"x": 1.0, "y": 1.0, "z": 1.0},
        }
        if self.kind == "unity":
            body["version"] = version      # Unity 会带 version，Web 不带
        await self.send(body)

    async def drag_end(self, object_id: str) -> None:
        await self.send({"type": "drag_end", "objectId": object_id})

    async def delete_furniture(self, object_id: str) -> None:
        await self.send({"type": "delete_furniture", "objectId": object_id})

    async def player_pose(self, x: float, y: float, z: float) -> None:
        await self.send({
            "type": "player_pose",
            "pose": {
                "head": {"pos": {"x": x, "y": y, "z": z},
                         "rot": {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}},
            },
        })

    # ---- 接收 ----------------------------------------------------
    async def wait_for(self, want: set[str], timeout: float = 4.0) -> list[dict]:
        got: list[dict] = []
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                raw = await asyncio.wait_for(
                    self.ws.recv(), timeout=max(0.05, deadline - time.monotonic()))
            except asyncio.TimeoutError:
                break
            msg = json.loads(raw)
            got.append(msg)
            if want and want.issubset({m.get("type") for m in got}):
                break
        self.absorb(got)
        return got

    async def wait_msg(self, pred, timeout: float = 4.0) -> list[dict]:
        """收消息直到 pred(msg) 为真。

        必须用这个而不是 wait_for：服务端会把 create_furniture/drag_update
        也广播回发送者，队列里可能残留自己的回声，按 type 匹配会提前返回。
        """
        got: list[dict] = []
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                raw = await asyncio.wait_for(
                    self.ws.recv(), timeout=max(0.05, deadline - time.monotonic()))
            except asyncio.TimeoutError:
                break
            msg = json.loads(raw)
            got.append(msg)
            if pred(msg):
                break
        self.absorb(got)
        return got

    async def drain(self, seconds: float = 0.6) -> list[dict]:
        got: list[dict] = []
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            try:
                raw = await asyncio.wait_for(
                    self.ws.recv(), timeout=max(0.05, deadline - time.monotonic()))
            except asyncio.TimeoutError:
                break
            got.append(json.loads(raw))
        self.absorb(got)
        return got

    def absorb(self, messages: list[dict]) -> None:
        """按真实客户端的状态机更新本地镜像。"""
        for m in messages:
            t = m.get("type")
            if t == "welcome":
                self.client_id = m.get("clientId")
            elif t == "sync_full":
                self.furniture = {i["objectId"]: i for i in m.get("state", [])}
            elif t == "presence_full":
                self.presence = list(m.get("users", []))
            elif t == "user_online":
                self.presence = [u for u in self.presence if u.get("clientId") != m.get("clientId")]
                self.presence.append(m)
            elif t == "user_offline":
                self.presence = [u for u in self.presence if u.get("clientId") != m.get("clientId")]
                self.poses.pop(m.get("clientId"), None)
            elif t in ("create_furniture", "drag_update"):
                if m.get("from") != self.client_id and m.get("payload"):
                    self.furniture[m["payload"]["objectId"]] = m["payload"]
            elif t == "delete_furniture":
                if m.get("from") != self.client_id and m.get("payload"):
                    self.furniture.pop(m["payload"]["objectId"], None)
            elif t == "player_pose":
                if m.get("clientId") != self.client_id:
                    self.poses[m["clientId"]] = m


async def open_peer(base_ws: str, kind: str, name: str) -> Peer:
    ws = await websockets.connect(f"{base_ws}/ws", max_size=8 * 1024 * 1024)
    return Peer(ws, kind, name)


# ======================================================================
# 场景
# ======================================================================

def err_codes(messages: list[dict]) -> list[str]:
    return [m.get("code") for m in messages if m.get("type") == "error"]


async def scenario_web_web(base_ws: str, room_id: str, token: str) -> None:
    section("I. Web ↔ Web")
    w1 = await open_peer(base_ws, "web", "W1")
    w2 = await open_peer(base_ws, "web", "W2")
    try:
        got1 = await w1.join(token, room_id)
        types1 = [m["type"] for m in got1]
        check({"welcome", "sync_full", "presence_full"}.issubset(set(types1)),
              "W1 join 拿到 welcome + sync_full + presence_full", f"types={types1}")

        got2 = await w2.join(token, room_id)
        check(w2.client_id is not None and w2.client_id != w1.client_id,
              "两个 Web 客户端拿到不同的 clientId",
              f"W1={w1.client_id} W2={w2.client_id}")

        online = await w1.wait_for({"user_online"})
        check(any(m.get("clientType") == "web" for m in online),
              "W2 上线广播到 W1（clientType=web）",
              f"types={[m['type'] for m in online]}")

        # ---- 新增家具：W1 在 Web 视口 (-2.5, 0, 1.75) 放置，yaw=90° ----
        oid = f"obj-{uuid.uuid4().hex[:8]}"
        web_pos = {"x": -2.5, "y": 0.0, "z": 1.75}
        web_rot = {"x": 0.0, "y": math.pi / 2, "z": 0.0}
        await w1.create_furniture(oid, "sofa_modern_01", web_pos, web_rot, web_space=True)
        got = await w2.wait_for({"create_furniture"})
        created = next((m for m in got if m["type"] == "create_furniture"), None)
        check(created is not None and created["payload"]["objectId"] == oid,
              "W1 新增家具实时同步到 W2", f"objectId={oid}")
        check(created is not None and created["payload"]["prefab"] == "sofa_modern_01",
              "W2 收到正确的 prefab", f"prefab={created['payload']['prefab'] if created else None}")

        # ---- 坐标往返：服务端 Unity 坐标 → 回推 Web 坐标应还原 ----
        back = server_to_placed(created["payload"])
        check(abs(back["position"][0] - web_pos["x"]) < 1e-6
              and abs(back["position"][2] - web_pos["z"]) < 1e-6,
              "坐标往返一致（Web → Unity 存储 → Web）",
              f"发出={web_pos} 回推={back['position']}")
        check(abs(back["yaw"] - web_rot["y"]) < 1e-6,
              "yaw 往返一致（90°）", f"发出={web_rot['y']:.6f} 回推={back['yaw']:.6f}")
        check(created["payload"]["pos"]["y"] == 0.0
              and created["payload"]["scale"] == {"x": 1.0, "y": 1.0, "z": 1.0},
              "服务端把家具强制落地 + 单位缩放",
              f"pos.y={created['payload']['pos']['y']} scale={created['payload']['scale']}")

        # ---- objectId 重复应被拒 ----
        await w1.create_furniture(oid, "sofa_modern_01", web_pos, web_rot, web_space=True)
        dup = await w1.wait_for({"error"})
        check("duplicate" in err_codes(dup), "重复 objectId 被拒（duplicate）",
              f"codes={err_codes(dup)}")

        # ---- 软锁互斥 ----
        await w1.drag_start(oid)
        l1 = await w1.wait_for({"furniture_locked"})
        l2 = await w2.wait_for({"furniture_locked"})
        check(any(m.get("objectId") == oid for m in l1) and any(m.get("objectId") == oid for m in l2),
              "W1 抢锁后双方都收到 furniture_locked", f"W1={err_codes(l1)} W2={err_codes(l2)}")
        check(next((m.get("by") for m in l2 if m["type"] == "furniture_locked"), None) == w1.client_id,
              "furniture_locked.by = W1 的 clientId")

        await w2.drag_start(oid)
        blocked = await w2.wait_for({"error"})
        check("furniture_locked" in err_codes(blocked),
              "持锁期间 W2 抢锁被拒（furniture_locked）", f"codes={err_codes(blocked)}")

        # ---- 拖拽同步 ----
        new_pos = {"x": 3.25, "y": 0.0, "z": -2.0}
        await w1.drag_update(oid, new_pos, {"x": 0.0, "y": 0.0, "z": 0.0}, web_space=True)
        upd = await w2.wait_for({"drag_update"})
        payload = next((m["payload"] for m in upd if m["type"] == "drag_update"), None)
        check(payload is not None and abs(server_to_placed(payload)["position"][0] - new_pos["x"]) < 1e-6,
              "W1 拖拽实时同步到 W2", f"served={payload['pos'] if payload else None}")
        check(payload is not None and payload["version"] >= 2,
              "服务端递增 version", f"version={payload['version'] if payload else None}")

        await w1.drag_end(oid)
        u1 = await w1.wait_for({"furniture_unlocked"})
        u2 = await w2.wait_for({"furniture_unlocked"})
        check(bool(u1) and bool(u2), "drag_end 后双方收到 furniture_unlocked")

        # ---- 删除 ----
        await w2.delete_furniture(oid)
        d1 = await w1.wait_for({"delete_furniture"})
        check(any(m["payload"]["objectId"] == oid for m in d1 if m.get("payload")),
              "W2 删除家具同步到 W1")
        residual = await w1.drain(0.4)
        check(not err_codes(residual), "以上流程未产生 error", f"codes={err_codes(residual)}")
    finally:
        await w1.ws.close()
        await w2.ws.close()


async def scenario_web_vr(base_ws: str, room_id: str, token: str) -> None:
    section("II. Web ↔ VR")
    w = await open_peer(base_ws, "web", "W")
    v = await open_peer(base_ws, "unity", "V")
    try:
        await w.join(token, room_id)
        got_v_join = await v.join(token, room_id)

        online = await w.wait_for({"user_online"})
        check(any(m.get("clientType") == "unity" for m in online),
              "VR 上线以 clientType=unity 广播给已在线 的 Web",
              f"types={[m['type'] for m in online]}")
        presence = next((m for m in got_v_join if m["type"] == "presence_full"), {"users": []})
        check(any(u.get("clientType") == "web" for u in presence["users"]),
              "VR join 时的 presence_full 已含在线的 Web（clientType=web）",
              f"users={[(u.get('clientType'), u.get('username')) for u in presence['users']]}")

        # ---- Web 放置 → VR 收到 Unity 坐标 ----
        oid_w = f"obj-{uuid.uuid4().hex[:8]}"
        web_pos = {"x": -1.5, "y": 0.0, "z": 2.5}
        await w.create_furniture(oid_w, "chair_01", web_pos,
                                 {"x": 0.0, "y": 0.0, "z": 0.0}, web_space=True)
        got_v = await v.wait_msg(
            lambda m: m.get("type") == "create_furniture"
            and m.get("payload", {}).get("objectId") == oid_w)
        payload_v = next((m["payload"] for m in got_v if m["type"] == "create_furniture"), None)
        check(payload_v is not None and payload_v["objectId"] == oid_w,
              "Web 新增家具同步到 VR")
        check(payload_v is not None and abs(payload_v["pos"]["x"] - (-web_pos["x"])) < 1e-6
              and abs(payload_v["pos"]["z"] - web_pos["z"]) < 1e-6,
              "Web→VR 坐标镜像正确（Unity.x = -Web.x, Unity.z = Web.z）",
              f"Web={web_pos} → Unity={payload_v['pos'] if payload_v else None}")

        # ---- VR 放置 → Web 取回 ----
        oid_v = f"obj-{uuid.uuid4().hex[:8]}"
        unity_pos = {"x": 4.0, "y": 0.0, "z": -1.0}
        await v.create_furniture(oid_v, "table_01", unity_pos,
                                 {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}, web_space=False)
        got_w = await w.wait_msg(
            lambda m: m.get("type") == "create_furniture"
            and m.get("payload", {}).get("objectId") == oid_v)
        payload_w = next((m["payload"] for m in got_w
                          if m.get("type") == "create_furniture"
                          and m["payload"]["objectId"] == oid_v), None)
        check(payload_w is not None, "VR 新增家具同步到 Web")
        check(payload_w is not None
              and abs(server_to_placed(payload_w)["position"][0] - (-unity_pos["x"])) < 1e-6,
              "VR→Web 坐标镜像正确（Web.x = -Unity.x）",
              f"Unity={unity_pos} → Web={server_to_placed(payload_w)['position'] if payload_w else None}")

        # ---- 跨端软锁互斥 ----
        await v.drag_start(oid_w)
        lw = await w.wait_for({"furniture_locked"})
        check(any(m.get("objectId") == oid_w for m in lw),
              "VR 抢锁同步给 Web", f"types={[m['type'] for m in lw]}")
        await w.drag_start(oid_w)
        blocked = await w.wait_for({"error"})
        check("furniture_locked" in err_codes(blocked),
              "VR 持锁时 Web 抢锁被拒", f"codes={err_codes(blocked)}")

        # ---- 跨端拖拽 ----
        moved = {"x": 5.5, "y": 0.0, "z": 3.5}
        await v.drag_update(oid_w, moved, {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}, web_space=False)
        dw = await w.wait_msg(
            lambda m: m.get("type") == "drag_update"
            and m.get("payload", {}).get("objectId") == oid_w)
        dp = next((m["payload"] for m in dw if m["type"] == "drag_update"), None)
        check(dp is not None and abs(server_to_placed(dp)["position"][0] - (-moved["x"])) < 1e-6,
              "VR 拖拽实时同步给 Web", f"served={dp['pos'] if dp else None}")
        await v.drag_end(oid_w)
        await w.wait_for({"furniture_unlocked"})

        # ---- 位姿中继（VR → Web 与 Web → VR）----
        await v.player_pose(1.0, 1.6, 2.0)
        pose_w = await w.wait_for({"player_pose"})
        pm = next((m for m in pose_w if m["type"] == "player_pose"), None)
        check(pm is not None and pm.get("clientType") == "unity" and pm.get("clientId") == v.client_id,
              "VR 位姿中继给 Web（clientType=unity）", f"msg={pm}")
        check(pm is not None and pm.get("pose", {}).get("head", {}).get("pos", {}).get("y") == 1.6,
              "位姿 head.pos 原样中继")

        await w.player_pose(-2.0, 1.7, 0.5)
        pose_v = await v.wait_for({"player_pose"})
        pmv = next((m for m in pose_v if m["type"] == "player_pose"), None)
        check(pmv is not None and pmv.get("clientType") == "web" and pmv.get("clientId") == w.client_id,
              "Web 位姿中继给 VR（clientType=web）", f"msg={pmv}")
    finally:
        await w.ws.close()
        await v.ws.close()


async def scenario_vr_vr(base_ws: str, room_id: str, token: str) -> None:
    section("III. VR ↔ VR")
    v1 = await open_peer(base_ws, "unity", "V1")
    v2 = await open_peer(base_ws, "unity", "V2")
    try:
        await v1.join(token, room_id)
        got2 = await v2.join(token, room_id)
        sync = next((m for m in got2 if m["type"] == "sync_full"), None)
        check(sync is not None, "V2 join 拿到房间快照")
        check(any(u.get("clientType") == "unity" for u in next(
            (m for m in got2 if m["type"] == "presence_full"), {"users": []})["users"]),
            "V2 的 presence_full 含另一台 VR（clientType=unity）",
            f"users={[u.get('clientType') for u in next((m for m in got2 if m['type'] == 'presence_full'), {'users': []})['users']]}")

        online = await v1.wait_for({"user_online"})
        check(any(m.get("clientType") == "unity" for m in online),
              "V2 上线广播到 V1", f"types={[m['type'] for m in online]}")

        # ---- 新增 ----
        oid = f"obj-{uuid.uuid4().hex[:8]}"
        await v1.create_furniture(oid, "lamp_01",
                                  {"x": 1.0, "y": 0.0, "z": 2.0},
                                  {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}, web_space=False)
        got = await v2.wait_for({"create_furniture"})
        cp = next((m["payload"] for m in got if m["type"] == "create_furniture"), None)
        check(cp is not None and cp["objectId"] == oid, "V1 新增家具同步到 V2")

        # ---- 倾斜姿态被规范化为纯朝向 ----
        tilted = {"x": 0.3, "y": 0.1, "z": 0.2, "w": 0.9}
        await v1.create_furniture(f"obj-{uuid.uuid4().hex[:8]}", "rug_01",
                                  {"x": 0.0, "y": 0.0, "z": 0.0}, tilted, web_space=False)
        got = await v2.wait_for({"create_furniture"})
        tp = next((m["payload"] for m in got if m["type"] == "create_furniture"), None)
        check(tp is not None and tp["rot"]["x"] == 0.0 and tp["rot"]["z"] == 0.0,
              "带倾斜的四元数被投影为纯 Y 轴朝向（x=z=0）",
              f"rot={tp['rot'] if tp else None}")

        # ---- 软锁互斥 ----
        await v1.drag_start(oid)
        await v2.wait_for({"furniture_locked"})
        await v2.drag_start(oid)
        blocked = await v2.wait_for({"error"})
        check("furniture_locked" in err_codes(blocked),
              "V1 持锁时 V2 抢锁被拒", f"codes={err_codes(blocked)}")

        # ---- 拖拽 ----
        await v1.drag_update(oid, {"x": -3.0, "y": 0.0, "z": 4.0},
                             {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}, web_space=False, version=7)
        got = await v2.wait_msg(lambda m: m.get("type") == "drag_update"
                                and m.get("payload", {}).get("objectId") == oid)
        dp = next((m["payload"] for m in got if m["type"] == "drag_update"), None)
        check(dp is not None and abs(dp["pos"]["x"] + 3.0) < 1e-6 and dp["pos"]["y"] == 0.0,
              "V1 拖拽同步到 V2（y 强制归零）", f"pos={dp['pos'] if dp else None}")
        # 服务端不采信客户端自报的 version：该家具建库时 version=1，本次 +1 → 2
        check(dp is not None and dp["version"] == 2,
              "version 由服务端自增（客户端上报的 7 被忽略）",
              f"version={dp['version'] if dp else None}（客户端上报 7）")
        await v1.drag_end(oid)
        await v2.wait_for({"furniture_unlocked"})

        # ---- 断线清理：锁释放 + user_offline ----
        await v1.drag_start(oid)
        await v2.wait_for({"furniture_locked"})
        await v1.ws.close()
        offline = await v2.wait_for({"user_offline", "furniture_unlocked"})
        codes = [m["type"] for m in offline]
        check("user_offline" in codes, "V1 断线后 V2 收到 user_offline", f"types={codes}")
        check("furniture_unlocked" in codes, "V1 断线后其持有的锁被释放", f"types={codes}")

        # ---- 位姿节流：1/15s 内只放行一次 ----
        await thrash_poses(base_ws, room_id, token, v2)
    finally:
        try:
            await v1.ws.close()
        except Exception:
            pass
        await v2.ws.close()


async def thrash_poses(base_ws: str, room_id: str, token: str, observer: Peer) -> None:
    """新客户端瞬时连发 20 帧位姿，验证 15Hz 节流。"""
    v3 = await open_peer(base_ws, "unity", "V3")
    try:
        await v3.join(token, room_id)
        await observer.wait_for({"user_online"})
        for i in range(20):
            await v3.player_pose(0.1 * i, 1.6, 0.0)
        got = await observer.wait_for({"player_pose"}, timeout=1.5)
        poses = [m for m in got if m["type"] == "player_pose"]
        check(len(poses) >= 1, "位姿至少中继一帧", f"frames={len(poses)}")
        check(len(poses) <= 3, "20 帧瞬时位姿被 15Hz 节流（≤3 次中继）", f"frames={len(poses)}")
    finally:
        await v3.ws.close()


async def scenario_snapshot_and_rejections(base_ws: str, room_id: str, token: str,
                                           expected_ids: set[str]) -> None:
    section("IV. 快照持久化 / 鉴权拒绝")
    late = await open_peer(base_ws, "unity", "Late")
    try:
        got = await late.join(token, room_id)
        sync = next((m for m in got if m["type"] == "sync_full"), None)
        ids = {i["objectId"] for i in (sync or {}).get("state", [])}
        check(ids == expected_ids,
              "后加入的客户端拿到与房间一致的全量快照",
              f"expect={sorted(expected_ids)} got={sorted(ids)}")
        check(all(i["pos"]["y"] == 0 for i in (sync or {}).get("state", [])),
              "快照中所有家具都已落地（y=0）")
    finally:
        await late.ws.close()

    # 无鉴权 join 必须被拒
    anon = await websockets.connect(f"{base_ws}/ws")
    try:
        await anon.send(json.dumps({"type": "join", "roomId": room_id, "clientType": "web"}))
        raw = await asyncio.wait_for(anon.recv(), timeout=4)
        msg = json.loads(raw)
        check(msg.get("code") == "authentication_required",
              "无 token 的 /ws join 被拒（authentication_required）", f"msg={msg}")
    finally:
        await anon.close()

    # clientType 非法
    bad = await websockets.connect(f"{base_ws}/ws")
    try:
        await bad.send(json.dumps({"type": "join", "token": token,
                                   "roomId": room_id, "clientType": "oculus"}))
        msg = json.loads(await asyncio.wait_for(bad.recv(), timeout=4))
        check(msg.get("code") == "authentication_required",
              "非法 clientType 被拒（只允许 web / unity）", f"msg={msg}")
    finally:
        await bad.close()

    # 未知房间
    miss = await websockets.connect(f"{base_ws}/ws")
    try:
        await miss.send(json.dumps({"type": "join", "token": token,
                                    "roomId": str(uuid.uuid4()), "clientType": "web"}))
        msg = json.loads(await asyncio.wait_for(miss.recv(), timeout=4))
        check(msg.get("code") == "room_not_found",
              "不存在的房间被拒（room_not_found）", f"msg={msg}")
    finally:
        await miss.close()


async def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="collabe2e_"))
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp/'t.sqlite3'}", poolclass=NullPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # 系统场景（房间户型）
    scene_id = f"scene-{uuid.uuid4().hex[:8]}"
    async with session_factory() as s:
        s.add(Scene(id=scene_id, name="E2E Scene", original_filename="e2e.glb",
                    file_path="e2e.glb", status="completed", is_system=True))
        await s.commit()

    app = build_app(session_factory)
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.05)

    base_http, base_ws = f"http://127.0.0.1:{port}", f"ws://127.0.0.1:{port}"

    try:
        async with httpx.AsyncClient(base_url=base_http, timeout=15) as http:
            # 两个账号：一个模拟 Web 用户，一个模拟 VR 用户
            tokens = {}
            for who in ("web_user", "vr_user"):
                uname = f"{who}_{uuid.uuid4().hex[:6]}"
                r = await http.post("/api/auth/register", json={
                    "username": uname, "email": f"{uname}@example.com", "password": "e2e-pass-123",
                })
                check(r.status_code == 201, f"注册账号 {who}", f"HTTP {r.status_code}")
                tokens[who] = r.json()["token"]

            token = tokens["web_user"]
            r = await http.post("/api/rooms",
                                json={"name": "E2E 协作房间", "scene_id": scene_id},
                                headers={"Authorization": f"Bearer {token}"})
            check(r.status_code == 201, "POST /api/rooms 创建公共房间",
                  f"HTTP {r.status_code} {r.text[:80]}")
            room_id = r.json()["id"]

            r = await http.get("/api/rooms", headers={"Authorization": f"Bearer {token}"})
            check(any(x["id"] == room_id for x in r.json().get("data", [])),
                  "房间出现在 GET /api/rooms 列表")

            await scenario_web_web(base_ws, room_id, token)
            await scenario_web_vr(base_ws, room_id, tokens["vr_user"])
            await scenario_vr_vr(base_ws, room_id, tokens["vr_user"])

            # 最终快照应与库内一致
            r = await http.get(f"/api/rooms/{room_id}", headers={"Authorization": f"Bearer {token}"})
            check(r.status_code == 200 and r.json()["id"] == room_id, "GET /api/rooms/{id} 可读")

            snap = await snapshot_ids(base_ws, room_id, token)
            await scenario_snapshot_and_rejections(base_ws, room_id, token, snap)
    finally:
        server.should_exit = True
        await task
        await engine.dispose()

    passed = sum(1 for ok, _, _ in RESULTS if ok)
    total = len(RESULTS)
    print("\n" + "=" * 70)
    print(f"结果：{passed}/{total} 通过")
    for ok, name, detail in RESULTS:
        if not ok:
            print(f"  未通过: {name}  {detail}")
    print("=" * 70)
    return 0 if passed == total else 1


async def snapshot_ids(base_ws: str, room_id: str, token: str) -> set[str]:
    peer = await open_peer(base_ws, "web", "probe")
    try:
        got = await peer.join(token, room_id)
        sync = next((m for m in got if m["type"] == "sync_full"), None)
        return {i["objectId"] for i in (sync or {}).get("state", [])}
    finally:
        await peer.ws.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
