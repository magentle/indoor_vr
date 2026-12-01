"""Room-scoped WebSocket registry, presence, state, and soft locks."""
from __future__ import annotations

import json
import time
from typing import Dict

from fastapi import WebSocket
from sqlalchemy import delete, select

from app.models.room import Room
from app.models.vr_furniture import VrFurniture
from app.models.vr_user import VrUser
from app.services.auth import new_uuid
from app.services.demo_furniture import demo_shell_payload
from app.websocket.protocol import nested_furniture


def room_dimensions(room: Room | None) -> dict | None:
    """`{"width", "depth", "height"}` for a room with a persisted floor plan.

    Only the AI blank room ever writes these columns (a layout may resize it);
    scanned rooms keep their geometry in the model, so they return None and the
    clients go on measuring the GLB instead.
    """
    if room is None:
        return None
    width, depth, height = room.room_width, room.room_depth, room.room_height
    if width is None or depth is None or height is None:
        return None
    return {"width": width, "depth": depth, "height": height}


class ConnectionManager:
    def __init__(self, session_factory):
        self.session_factory = session_factory
        self._clients: Dict[str, dict] = {}
        self._rooms: Dict[str, set[str]] = {}
        self._locks: Dict[str, dict] = {}

    @property
    def user_count(self) -> int:
        return sum(1 for client in self._clients.values() if client.get("joined"))

    async def connect(self, websocket: WebSocket) -> str:
        await websocket.accept()
        client_id = new_uuid()
        self._clients[client_id] = {
            "ws": websocket,
            "ip": websocket.client.host if websocket.client else "unknown",
            "joined": False,
        }
        return client_id

    async def activate_client(
        self,
        client_id: str,
        *,
        account_id: str | None,
        username: str,
        client_type: str,
        room_id: str,
    ) -> None:
        client = self._clients[client_id]
        client.update(
            {
                "joined": True,
                "ready": False,
                "account_id": account_id,
                "username": username,
                "client_type": client_type,
                "room_id": room_id,
            }
        )
        self._rooms.setdefault(room_id, set()).add(client_id)
        async with self.session_factory() as session:
            await session.execute(delete(VrUser).where(VrUser.id == client_id))
            session.add(
                VrUser(
                    id=client_id,
                    account_id=account_id,
                    username=username,
                    client_type=client_type,
                    room_id=room_id,
                    ip=client["ip"],
                )
            )
            await session.commit()

    def client(self, client_id: str) -> dict:
        return self._clients.get(client_id, {})

    def get_room_users(self, room_id: str) -> set[str]:
        return set(self._rooms.get(room_id, set()))

    def is_account_in_room(self, room_id: str, account_id: str) -> bool:
        return any(
            self._clients.get(client_id, {}).get("account_id") == account_id
            for client_id in self._rooms.get(room_id, set())
        )

    async def _send(self, client_id: str, message: dict) -> None:
        client = self._clients.get(client_id)
        if not client:
            return
        try:
            await client["ws"].send_text(json.dumps(message, ensure_ascii=False))
        except Exception:
            pass

    async def send_error(self, client_id: str, message: str, code: str = "error") -> None:
        await self._send(client_id, {"type": "error", "code": code, "message": message})

    async def broadcast_to_room(
        self,
        room_id: str,
        message: dict,
        *,
        except_client_id: str | None = None,
    ) -> None:
        for client_id in list(self._rooms.get(room_id, set())):
            if client_id != except_client_id and self._clients.get(client_id, {}).get("ready", True):
                await self._send(client_id, message)

    async def send_sync_full(self, client_id: str) -> None:
        client = self._clients.get(client_id)
        if not client or not client.get("joined"):
            return
        async with self.session_factory() as session:
            result = await session.execute(
                select(VrFurniture)
                .where(VrFurniture.room_id == client["room_id"])
                .order_by(VrFurniture.id)
            )
            furniture = result.scalars().all()
            demo = await demo_shell_payload(session, client["room_id"])
            room = await session.get(Room, client["room_id"])
        message: dict = {
            "type": "sync_full",
            "state": [nested_furniture(item) for item in furniture],
            "srvTs": int(time.time() * 1000),
        }
        if demo:
            # Preset rooms draw their props from the shell model; the client hides
            # every baked locator and re-creates only the ones still in `state`.
            message["demo"] = demo
        dimensions = room_dimensions(room)
        if dimensions:
            # The room was resized (AI blank room), so every client must redraw
            # its shell at these dimensions instead of its local default.
            message["room"] = dimensions
        await self._send(client_id, message)

    async def broadcast_sync_full(self, room_id: str) -> None:
        for client_id in list(self._rooms.get(room_id, set())):
            await self.send_sync_full(client_id)

    async def send_presence_full(self, client_id: str) -> None:
        client = self._clients.get(client_id, {})
        users = []
        for other_id in self._rooms.get(client.get("room_id", ""), set()):
            other = self._clients.get(other_id, {})
            if other_id != client_id and not other.get("ready", True):
                continue
            users.append(self._presence(other_id, other))
        await self._send(client_id, {"type": "presence_full", "users": users})

    @staticmethod
    def _presence(client_id: str, client: dict) -> dict:
        return {
            "userId": client.get("account_id"),
            "username": client.get("username", "Anonymous"),
            "clientId": client_id,
            "clientType": client.get("client_type", "web"),
            "pose": client.get("pose") if time.monotonic()-client.get("pose_at", -100) < 5 else None,
        }

    async def broadcast_user_online(self, client_id: str) -> None:
        client = self._clients.get(client_id, {})
        client["ready"] = True
        await self.broadcast_to_room(
            client.get("room_id", ""),
            {
                "type": "user_online",
                **self._presence(client_id, client),
                "srvTs": int(time.time() * 1000),
            },
            except_client_id=client_id,
        )

    async def update_heartbeat(self, client_id: str) -> None:
        async with self.session_factory() as session:
            result = await session.execute(select(VrUser).where(VrUser.id == client_id))
            user = result.scalar_one_or_none()
            if user:
                from sqlalchemy import func

                user.last_heartbeat = func.now()
                await session.commit()

    def _purge_expired_locks(self) -> None:
        now = time.monotonic()
        for object_id, lock in list(self._locks.items()):
            if lock["expires_at"] <= now:
                del self._locks[object_id]

    def acquire_lock(
        self,
        room_id: str,
        object_id: str,
        client_id: str,
        timeout_seconds: float,
    ) -> tuple[bool, str | None]:
        self._purge_expired_locks()
        current = self._locks.get(object_id)
        if current and current["client_id"] != client_id:
            return False, current["client_id"]
        self._locks[object_id] = {
            "room_id": room_id,
            "client_id": client_id,
            "expires_at": time.monotonic() + timeout_seconds,
        }
        return True, client_id

    def release_lock(self, object_id: str, client_id: str | None = None) -> bool:
        current = self._locks.get(object_id)
        if not current or (client_id and current["client_id"] != client_id):
            return False
        del self._locks[object_id]
        return True

    def renew_lock(self, object_id: str, client_id: str, timeout_seconds: float) -> bool:
        self._purge_expired_locks()
        current = self._locks.get(object_id)
        if not current or current["client_id"] != client_id:
            return False
        current["expires_at"] = time.monotonic() + timeout_seconds
        return True

    def release_client_locks(self, client_id: str) -> list[tuple[str, str]]:
        released = []
        for object_id, lock in list(self._locks.items()):
            if lock["client_id"] == client_id:
                released.append((lock["room_id"], object_id))
                del self._locks[object_id]
        return released

    def release_room_locks(self, room_id: str) -> None:
        for object_id, lock in list(self._locks.items()):
            if lock["room_id"] == room_id:
                del self._locks[object_id]

    async def disconnect(self, client_id: str) -> None:
        client = self._clients.pop(client_id, None)
        if not client:
            return
        room_id = client.get("room_id")
        if room_id in self._rooms:
            self._rooms[room_id].discard(client_id)
            if not self._rooms[room_id]:
                del self._rooms[room_id]

        released = self.release_client_locks(client_id)
        async with self.session_factory() as session:
            await session.execute(delete(VrUser).where(VrUser.id == client_id))
            await session.commit()

        if client.get("joined") and room_id:
            await self.broadcast_to_room(
                room_id,
                {
                    "type": "user_offline",
                    **self._presence(client_id, client),
                    "srvTs": int(time.time() * 1000),
                },
            )
        for released_room, object_id in released:
            await self.broadcast_to_room(
                released_room,
                {"type": "furniture_unlocked", "objectId": object_id},
            )

    async def close_room(self, room_id: str, reason: str) -> None:
        for client_id in list(self._rooms.get(room_id, set())):
            await self._send(
                client_id,
                {"type": "room_deleted", "roomId": room_id, "message": reason},
            )
            client = self._clients.get(client_id)
            if client:
                try:
                    await client["ws"].close(code=4004, reason=reason)
                except Exception:
                    pass
            await self.disconnect(client_id)
