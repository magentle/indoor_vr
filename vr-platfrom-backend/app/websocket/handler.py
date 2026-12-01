"""Authenticated room-scoped collaboration protocol."""
from __future__ import annotations

import asyncio
import json
import math
import time
import uuid

from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy import delete, select

from app.config import settings
from app.models.room import Room
from app.models.scene import Scene
from app.services.office_interactions import upgrade_office_room, retired_office_locator
from app.models.vr_furniture import VrFurniture
from app.services.auth import decode_token
from app.services.furniture_properties import normalize_properties, read_properties, write_properties
from app.websocket.manager import ConnectionManager
from app.websocket.poses import normalize_pose
from app.websocket.protocol import (
    canonical_transform,
    extract_payload,
    nested_furniture,
    supported_height,
    vector,
)


class WsHandler:
    def __init__(self, manager: ConnectionManager, session_factory):
        self.manager = manager
        self.session_factory = session_factory

    async def handle_client(self, websocket: WebSocket):
        client_id = await self.manager.connect(websocket)
        try:
            while True:
                timeout = (
                    settings.websocket_join_timeout_seconds
                    if not self.manager.client(client_id).get("joined")
                    else None
                )
                raw = await asyncio.wait_for(websocket.receive_text(), timeout=timeout)
                try:
                    message = json.loads(raw)
                except json.JSONDecodeError:
                    await self.manager.send_error(client_id, "Invalid JSON", "invalid_json")
                    continue
                if not isinstance(message, dict):
                    await self.manager.send_error(client_id, "Message must be an object")
                    continue
                await self._dispatch(client_id, message)
        except (WebSocketDisconnect, asyncio.TimeoutError):
            pass
        except Exception as exc:
            await self.manager.send_error(client_id, "Internal collaboration error")
            print(f"[WS] client error: {exc}")
        finally:
            await self.manager.disconnect(client_id)

    async def _dispatch(self, client_id: str, message: dict) -> None:
        message_type = message.get("type", "")
        if message_type == "join":
            await self._join(client_id, message)
            return
        client = self.manager.client(client_id)
        if not client.get("joined"):
            await self.manager.send_error(client_id, "Join is required", "join_required")
            return

        handlers = {
            "ping": self._ping,
            "player_pose": self._player_pose,
            "create_furniture": self._create,
            "drag_start": self._drag_start,
            "drag_keepalive": self._drag_keepalive,
            "drag_update": self._drag_update,
            "drag_end": self._drag_end,
            "delete_furniture": self._delete,
        }
        handler = handlers.get(message_type)
        if handler:
            await handler(client_id, message)
        else:
            await self.manager.send_error(
                client_id,
                f"Unknown message type: {message_type}",
                "unknown_type",
            )

    async def _join(self, client_id: str, message: dict) -> None:
        if self.manager.client(client_id).get("joined"):
            await self.manager.send_error(client_id, "Already joined")
            return

        token = str(message.get("token") or "")
        payload = decode_token(token) if token else None
        room_id = str(message.get("roomId") or "default")
        client_type = str(message.get("clientType") or "")

        if not payload or client_type not in {"web", "unity"}:
            await self.manager.send_error(
                client_id,
                "Valid token and clientType are required",
                "authentication_required",
            )
            return

        async with self.session_factory() as session:
            result = await session.execute(
                select(Room).where(Room.id == room_id, Room.is_active.is_(True)).with_for_update()
            )
            room = result.scalar_one_or_none()
            if not room:
                await self.manager.send_error(client_id, "Room not found", "room_not_found")
                return
            scene = await session.get(Scene, room.scene_id) if room.scene_id else None
            if await upgrade_office_room(session, room, scene):
                await session.commit()

        await self.manager.activate_client(
            client_id,
            account_id=payload.get("userId"),
            username=payload.get("username", "Anonymous"),
            client_type=client_type,
            room_id=room_id,
        )
        await self.manager._send(
            client_id,
            {
                "type": "welcome",
                "checkpointSeconds": settings.furniture_checkpoint_seconds,
                "userId": payload.get("userId"),
                "clientId": client_id,
                "roomId": room_id,
            },
        )
        await self.manager.send_sync_full(client_id)
        await self.manager.send_presence_full(client_id)
        await self.manager.broadcast_user_online(client_id)

    async def _ping(self, client_id: str, message: dict) -> None:
        del message
        await self.manager.update_heartbeat(client_id)
        await self.manager._send(
            client_id,
            {"type": "pong", "ts": int(time.time() * 1000)},
        )

    async def _player_pose(self, client_id: str, message: dict) -> None:
        client = self.manager.client(client_id)
        now = time.monotonic()
        if now - client.get("pose_at", -100) < 0.2:
            return
        try:
            pose = normalize_pose(message.get("pose"))
        except ValueError as exc:
            await self.manager.send_error(client_id, str(exc), "invalid_pose")
            return
        client["pose_at"] = now
        client["pose"] = pose
        await self.manager.broadcast_to_room(client["room_id"], {
            "type": "player_pose", **self.manager._presence(client_id, client),
            "srvTs": int(time.time()*1000),
        }, except_client_id=client_id)

    async def _room_furniture(self, client_id: str, object_id: str):
        client = self.manager.client(client_id)
        async with self.session_factory() as session:
            result = await session.execute(
                select(VrFurniture).where(
                    VrFurniture.object_id == object_id,
                    VrFurniture.room_id == client["room_id"],
                )
            )
            return result.scalar_one_or_none()

    async def _create(self, client_id: str, message: dict) -> None:
        payload = extract_payload(message)
        object_id = str(payload.get("objectId") or uuid.uuid4())
        prefab = str(payload.get("prefab") or payload.get("modelId") or "").strip()
        if not prefab:
            await self.manager.send_error(client_id, "prefab is required", "invalid_payload")
            return
        if retired_office_locator(prefab):
            await self.manager.send_error(client_id, "Office 小物件已归入桌柜，请操作整组家具", "grouped_prop")
            return
        try:
            properties = normalize_properties(payload.get('properties'))
        except ValueError as exc:
            await self.manager.send_error(client_id, str(exc), 'invalid_properties')
            return
        pos, rot, scale = canonical_transform(
            vector(payload, "pos", "pos", {"x": 0, "y": 0, "z": 0}),
            vector(payload, "rot", "rot", {"x": 0, "y": 0, "z": 0, "w": 1}),
            properties['upright'],
        )
        client = self.manager.client(client_id)

        async with self.session_factory() as session:
            result = await session.execute(
                select(VrFurniture.id).where(VrFurniture.object_id == object_id)
            )
            if result.first():
                await self.manager.send_error(client_id, "objectId already exists", "duplicate")
                return
            item = VrFurniture(
                object_id=object_id,
                room_id=client["room_id"],
                created_by=client.get("account_id"),
                prefab_name=prefab,
                pos_x=pos["x"], pos_y=pos["y"], pos_z=pos["z"],
                rot_x=rot["x"], rot_y=rot["y"], rot_z=rot["z"], rot_w=rot["w"],
                scale_x=scale["x"], scale_y=scale["y"], scale_z=scale["z"],
                version=1,
            )
            write_properties(item, properties)
            session.add(item)
            await session.commit()
        await self.manager.broadcast_to_room(
            client["room_id"],
            {
                "type": "create_furniture",
                "from": client_id,
                "payload": nested_furniture(item),
                "srvTs": int(time.time() * 1000),
            },
        )

    async def _drag_start(self, client_id: str, message: dict) -> None:
        payload = extract_payload(message)
        object_id = str(payload.get("objectId") or "")
        client = self.manager.client(client_id)
        if not object_id or not await self._room_furniture(client_id, object_id):
            await self.manager.send_error(client_id, "Furniture not found", "not_found")
            return
        acquired, owner = self.manager.acquire_lock(
            client["room_id"],
            object_id,
            client_id,
            settings.furniture_lock_timeout_seconds,
        )
        if not acquired:
            await self._reject_locked_edit(client_id, object_id, owner)
            return
        await self.manager.broadcast_to_room(
            client["room_id"],
            {"type": "furniture_locked", "objectId": object_id, "by": owner},
        )

    async def _drag_update(self, client_id: str, message: dict) -> None:
        payload = extract_payload(message)
        object_id = str(payload.get("objectId") or "")
        client = self.manager.client(client_id)
        acquired, owner = self.manager.acquire_lock(
            client["room_id"],
            object_id,
            client_id,
            settings.furniture_lock_timeout_seconds,
        )
        if not acquired:
            await self._reject_locked_edit(client_id, object_id, owner)
            return

        async with self.session_factory() as session:
            result = await session.execute(
                select(VrFurniture).where(
                    VrFurniture.object_id == object_id,
                    VrFurniture.room_id == client["room_id"],
                )
            )
            item = result.scalar_one_or_none()
            if not item:
                self.manager.release_lock(object_id, client_id)
                await self.manager.send_error(client_id, "Furniture not found", "not_found")
                return
            # Validate before touching the persisted checkpoint. Never turn NaN
            # or an overflowing value into an apparently valid origin position.
            try:
                properties = normalize_properties(payload.get('properties', read_properties(item)))
                for name in ("pos", "rot", "scale"):
                    values = payload.get(name, {})
                    if not isinstance(values, dict):
                        raise ValueError("Invalid transform")
                    for value in values.values():
                        if isinstance(value, bool) or not math.isfinite(float(value)):
                            raise ValueError("Non-finite transform")
                raw_pos = vector(payload, "pos", "pos", {"x": item.pos_x, "y": item.pos_y, "z": item.pos_z})
                if any(not math.isfinite(float(v)) or abs(float(v)) > 10000 for v in raw_pos.values()):
                    raise ValueError("Position out of supported range")
                # Height is a real coordinate (props stand on desks and
                # shelves), but it must stay inside a plausible room.
                if not supported_height(float(raw_pos["y"])):
                    raise ValueError("Furniture height out of supported range")
                if any(abs(float(v) - 1) > 0.001 for v in payload.get("scale", {}).values()):
                    raise ValueError("Furniture scale is fixed")
                if properties['upright'] and any(abs(float(payload.get("rot", {}).get(axis, 0))) > 0.001 for axis in ("x", "z")):
                    raise ValueError("Furniture rotation must be yaw-only")
            except (ValueError, TypeError, OverflowError):
                await self.manager._send(client_id, {
                    "type": "furniture_rollback", "payload": nested_furniture(item),
                    "message": "位置数据不合法，已恢复到上次保存的位置",
                })
                return
            pos, rot, scale = canonical_transform(
                vector(payload, "pos", "pos", {"x": item.pos_x, "y": item.pos_y, "z": item.pos_z}),
                vector(payload, "rot", "rot", {"x": item.rot_x, "y": item.rot_y, "z": item.rot_z, "w": item.rot_w}),
                properties['upright'],
            )
            old = nested_furniture(item)
            if old["pos"] == pos and old["rot"] == rot and old["scale"] == scale and old['properties'] == properties:
                return  # A held-but-stationary object does not create a new checkpoint.
            item.pos_x, item.pos_y, item.pos_z = pos["x"], pos["y"], pos["z"]
            item.rot_x, item.rot_y, item.rot_z, item.rot_w = rot["x"], rot["y"], rot["z"], rot["w"]
            item.scale_x, item.scale_y, item.scale_z = scale["x"], scale["y"], scale["z"]
            item.version = (item.version or 0) + 1
            write_properties(item, properties)
            await session.commit()
            outgoing = nested_furniture(item)
        await self.manager.broadcast_to_room(
            client["room_id"],
            {
                "type": "drag_update",
                "from": client_id,
                "payload": outgoing,
                "srvTs": int(time.time() * 1000),
            },
        )

    async def _drag_keepalive(self, client_id: str, message: dict) -> None:
        object_id = str(extract_payload(message).get("objectId") or "")
        # A small memory-only lease renewal, not a database read/write.
        if not self.manager.renew_lock(object_id, client_id, settings.furniture_lock_timeout_seconds):
            await self._reject_locked_edit(client_id, object_id, None)

    async def _reject_locked_edit(self, client_id: str, object_id: str, owner: str | None) -> None:
        item = await self._room_furniture(client_id, object_id)
        await self.manager._send(client_id, {
            "type": "error", "code": "furniture_locked", "objectId": object_id, "by": owner,
            "message": "家具正由其他用户操作，已恢复共享位置",
            "payload": nested_furniture(item) if item else None,
        })

    async def _drag_end(self, client_id: str, message: dict) -> None:
        object_id = str(extract_payload(message).get("objectId") or "")
        client = self.manager.client(client_id)
        if self.manager.release_lock(object_id, client_id):
            await self.manager.broadcast_to_room(
                client["room_id"],
                {"type": "furniture_unlocked", "objectId": object_id},
            )

    async def _delete(self, client_id: str, message: dict) -> None:
        object_id = str(extract_payload(message).get("objectId") or "")
        client = self.manager.client(client_id)
        acquired, _ = self.manager.acquire_lock(
            client["room_id"],
            object_id,
            client_id,
            settings.furniture_lock_timeout_seconds,
        )
        if not acquired:
            await self.manager.send_error(
                client_id,
                "Furniture is controlled by another user",
                "furniture_locked",
            )
            return
        async with self.session_factory() as session:
            result = await session.execute(
                select(VrFurniture).where(
                    VrFurniture.object_id == object_id,
                    VrFurniture.room_id == client["room_id"],
                )
            )
            item = result.scalar_one_or_none()
            if not item:
                self.manager.release_lock(object_id, client_id)
                await self.manager.send_error(client_id, "Furniture not found", "not_found")
                return
            await session.delete(item)
            await session.commit()
        self.manager.release_lock(object_id, client_id)
        await self.manager.broadcast_to_room(
            client["room_id"],
            {
                "type": "delete_furniture",
                "from": client_id,
                "payload": {"objectId": object_id},
                "srvTs": int(time.time() * 1000),
            },
        )
