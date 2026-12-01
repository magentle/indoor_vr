"""AI layout proxy, validation, atomic replacement, and sync checks."""
from __future__ import annotations

import asyncio
import math
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

import app.models  # noqa: F401
from app.api.ai_layout import (
    ai_layout_service,
    furniture_proxy,
    router as ai_layout_router,
)
from app.api.auth import router as auth_router
from app.api.model_loader import router as model_loader_router
from app.api.room import router as room_router
from app.config import Settings
from app.database import Base, get_session
from app.models.scene import Scene
from app.models.vr_furniture import VrFurniture
from app.schemas.ai_layout import AILayoutGenerateRequest
from app.services.ai_layout import (
    AILayoutInvalidResponse,
    AILayoutService,
    AILayoutUnavailable,
    _bbox_size,
)
from app.services.empty_room_asset import empty_room_glb
from app.services.furniture_proxy import FurnitureServiceUnavailable
from app.websocket.handler import WsHandler
from app.websocket.manager import ConnectionManager


@pytest.fixture(autouse=True)
def offline_catalog_index(monkeypatch):
    """Keep tests off the campus network: fall back to the request catalogue."""

    async def unavailable() -> set[str]:
        raise FurnitureServiceUnavailable("Campus furniture service is not configured")

    monkeypatch.setattr(furniture_proxy, "fetch_catalog_ids", unavailable)


@pytest.fixture()
def ai_app(tmp_path: Path):
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{tmp_path / 'ai-layout.sqlite3'}",
        poolclass=NullPool,
    )
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def prepare():
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    asyncio.run(prepare())
    app = FastAPI()
    app.include_router(auth_router)
    app.include_router(model_loader_router)
    app.include_router(room_router)
    app.include_router(ai_layout_router)

    async def test_session():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = test_session
    manager = ConnectionManager(session_factory)
    app.state.ws_manager = manager
    app.router.add_websocket_route("/ws", WsHandler(manager, session_factory).handle_client)
    yield app, session_factory
    asyncio.run(engine.dispose())


def register(client: TestClient, username: str) -> tuple[str, str]:
    response = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": f"{username}@example.test",
            "password": "secret123",
        },
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    return payload["token"], payload["user"]["id"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def seed_scene(session_factory, owner_id: str) -> None:
    async with session_factory() as session:
        session.add(
            Scene(
                id="ai-scan",
                name="AI scan",
                original_filename="room.glb",
                file_path="uploads/room.glb",
                model_path="models/room.glb",
                status="completed",
                user_id=owner_id,
            )
        )
        await session.commit()


async def room_furniture(session_factory, room_id: str) -> list[VrFurniture]:
    async with session_factory() as session:
        result = await session.execute(
            select(VrFurniture)
            .where(VrFurniture.room_id == room_id)
            .order_by(VrFurniture.id)
        )
        return list(result.scalars().all())


def ai_request() -> dict:
    return {
        "query": "Create a bedroom",
        "use_llm": True,
        "room": {"width": 6, "depth": 5, "height": 2.8},
        "available_furniture": [
            {"model_id": "bed-1", "name": "Bed", "size": [2, 1, 1.6]},
            {"model_id": "desk-1", "name": "Desk", "size": [1.2, 0.8, 0.6]},
        ],
    }


def test_ai_layout_requires_an_active_room_connection(ai_app):
    app, session_factory = ai_app
    with TestClient(app) as client:
        token, owner_id = register(client, "ai_owner")
        asyncio.run(seed_scene(session_factory, owner_id))
        room = client.post(
            "/api/rooms",
            headers=bearer(token),
            json={"name": "AI room", "scene_id": "ai-scan"},
        ).json()
        response = client.post(
            f"/api/rooms/{room['id']}/ai-layout",
            headers=bearer(token),
            json=ai_request(),
        )
        assert response.status_code == 403


def test_ai_layout_atomically_replaces_and_broadcasts(ai_app, monkeypatch):
    app, session_factory = ai_app

    async def fake_generate(_request):
        return {
            "conversation_id": "conversation-1",
            "answer": 'Result: {"summary":"Calm bedroom","design_decisions":["Clear path"]}',
            "scene_json": {
                "room_size": {"x": 6, "y": 2.8, "z": 5},
                "bboxes": [
                    {
                        "model_jid": "bed-1",
                        "position": [1, 4, 0],
                        "rotation": [0, 0, 0, 1],
                        "size": [2, 1, 1.6],
                    },
                    {
                        "model_jid": "desk-1",
                        "position": [1, 0, 0],
                        "rotation": [0.2, 0.3, 0.4, 0.8],
                        "size": [1.2, 0.8, 0.6],
                    },
                ],
            },
        }

    monkeypatch.setattr(ai_layout_service, "generate", fake_generate)
    with TestClient(app) as client:
        token, owner_id = register(client, "connected_owner")
        asyncio.run(seed_scene(session_factory, owner_id))
        room = client.post(
            "/api/rooms",
            headers=bearer(token),
            json={"name": "Connected AI room", "scene_id": "ai-scan"},
        ).json()
        with client.websocket_connect("/ws") as socket:
            socket.send_json(
                {
                    "type": "join",
                    "token": token,
                    "roomId": room["id"],
                    "clientType": "web",
                }
            )
            assert [socket.receive_json()["type"] for _ in range(3)] == [
                "welcome",
                "sync_full",
                "presence_full",
            ]
            response = client.post(
                f"/api/rooms/{room['id']}/ai-layout",
                headers=bearer(token),
                json=ai_request(),
            )
            assert response.status_code == 200, response.text
            assert response.json()["furniture_count"] == 2
            assert response.json()["summary"] == "Calm bedroom"
            sync = socket.receive_json()
            assert sync["type"] == "sync_full"
            assert len(sync["state"]) == 2
            assert all(item["pos"]["y"] == 0 for item in sync["state"])
            assert all(item["scale"] == {"x": 1.0, "y": 1.0, "z": 1.0} for item in sync["state"])

        rows = asyncio.run(room_furniture(session_factory, room["id"]))
        assert len(rows) == 2
        assert {row.prefab_name for row in rows} == {"bed-1", "desk-1"}
        assert all(row.pos_y == 0 for row in rows)
        assert all(row.rot_x == 0 and row.rot_z == 0 for row in rows)


async def _fake_resizing_generate(_request):
    return {
        "status": "complete",
        "complete": True,
        "scene_json": {
            # The upstream's own floor plan: 5.0 x 4.0 x 2.8 m.
            "room_bbox_aabb": {"min": [-2.5, 0, -2.0], "max": [2.5, 2.8, 2.0]},
            "bboxes": [
                {
                    "model_jid": "bed-1",
                    "position": [0, 0, 0],
                    "rotation": [0, 0, 0, 1],
                    "size": [2, 1, 1.6],
                }
            ],
        },
    }


def _join_room(socket, token: str, room_id: str) -> dict:
    """Join and return the initial `sync_full` payload."""
    socket.send_json(
        {"type": "join", "token": token, "roomId": room_id, "clientType": "web"}
    )
    messages = [socket.receive_json() for _ in range(3)]
    assert [message["type"] for message in messages] == [
        "welcome",
        "sync_full",
        "presence_full",
    ]
    return messages[1]


def _seed_blank_room_scene(session_factory) -> None:
    async def seed():
        async with session_factory() as session:
            session.add(
                Scene(
                    id="demo-ai_empty_room",
                    name="AI blank room",
                    original_filename="AI_empty_room.glb",
                    file_path="planner/public/assets/models/AI_empty_room.glb",
                    status="completed",
                    user_id=None,
                    is_system=True,
                )
            )
            await session.commit()

    asyncio.run(seed())


def test_ai_blank_room_adopts_the_upstream_dimensions(ai_app, monkeypatch):
    app, session_factory = ai_app
    monkeypatch.setattr(ai_layout_service, "generate", _fake_resizing_generate)
    with TestClient(app) as client:
        token, _ = register(client, "blank_room_owner")
        _seed_blank_room_scene(session_factory)
        room = client.post(
            "/api/rooms",
            headers=bearer(token),
            json={"name": "Blank AI room", "scene_id": "demo-ai_empty_room"},
        ).json()
        with client.websocket_connect("/ws") as socket:
            _join_room(socket, token, room["id"])
            response = client.post(
                f"/api/rooms/{room['id']}/ai-layout",
                headers=bearer(token),
                json=ai_request(),
            )
            assert response.status_code == 200, response.text
            assert response.json()["room"] == {
                "width": 5.0,
                "depth": 4.0,
                "height": 2.8,
            }
            # The resized floor plan is broadcast with the new snapshot, so the
            # other clients in the room redraw their shell as well.
            sync = socket.receive_json()
            assert sync["type"] == "sync_full"
            assert sync["room"] == {"width": 5.0, "depth": 4.0, "height": 2.8}

        # Persisted: the room metadata and any later join see the same plan.
        stored = client.get(
            f"/api/rooms/{room['id']}", headers=bearer(token)
        ).json()
        assert stored["room_width"] == 5.0
        assert stored["room_depth"] == 4.0
        assert stored["room_height"] == 2.8
        with client.websocket_connect("/ws") as socket:
            sync = _join_room(socket, token, room["id"])
        assert sync["room"] == {"width": 5.0, "depth": 4.0, "height": 2.8}


def test_scanned_room_keeps_its_shared_dimensions(ai_app, monkeypatch):
    app, session_factory = ai_app
    monkeypatch.setattr(ai_layout_service, "generate", _fake_resizing_generate)
    with TestClient(app) as client:
        token, owner_id = register(client, "scanned_room_owner")
        asyncio.run(seed_scene(session_factory, owner_id))
        room = client.post(
            "/api/rooms",
            headers=bearer(token),
            json={"name": "Scanned AI room", "scene_id": "ai-scan"},
        ).json()
        with client.websocket_connect("/ws") as socket:
            _join_room(socket, token, room["id"])
            response = client.post(
                f"/api/rooms/{room['id']}/ai-layout",
                headers=bearer(token),
                json=ai_request(),
            )
            assert response.status_code == 200, response.text
            sync = socket.receive_json()
        # Web and Unity share this room's geometry, so the AI's 5x4 must be
        # ignored in favour of the dimensions the request carried — and never
        # persisted or broadcast, because the client measures the GLB itself.
        assert response.json()["room"] == {
            "width": 6.0,
            "depth": 5.0,
            "height": 2.8,
        }
        assert "room" not in sync
        stored = client.get(
            f"/api/rooms/{room['id']}", headers=bearer(token)
        ).json()
        assert stored["room_width"] is None
        assert stored["room_depth"] is None
        assert stored["room_height"] is None


def test_invalid_ai_result_is_rejected_before_replacement():
    service = AILayoutService(Settings(ai_layout_service_url="http://ai.test"))
    request = AILayoutGenerateRequest.model_validate(ai_request())
    with pytest.raises(AILayoutInvalidResponse):
        service.normalize({"answer": "No structured scene"}, request)


def test_normalize_accepts_ids_outside_the_client_catalogue():
    """The browser only pages in part of the catalogue; the server does not."""
    service = AILayoutService(Settings(ai_layout_service_url="http://ai.test"))
    request = AILayoutGenerateRequest.model_validate(ai_request())
    data = {
        "status": "complete",
        "complete": True,
        "scene_json": {
            "bboxes": [
                {
                    "model_jid": "sofa-999",
                    "position": [0, 0, 0],
                    "rotation": [0, 0, 0, 1],
                    "bbox_aabb": {"min": [-1, 0, -0.45], "max": [1, 0.7, 0.45]},
                }
            ]
        },
    }

    # Without the full index the id is unknown and the whole result is dropped.
    with pytest.raises(AILayoutInvalidResponse):
        service.normalize(data, request)

    result = service.normalize(data, request, known_model_ids={"sofa-999"})
    assert [item["prefab"] for item in result["furniture"]] == ["sofa-999"]
    assert result["complete"] is True


def test_size_is_recovered_from_world_space_corners():
    """A rotated AABB must not be treated as the furniture's local extents."""
    theta = math.pi / 2
    quaternion = (0.0, math.sin(theta / 2), 0.0, math.cos(theta / 2))
    corners = [
        [z, y, -x]  # local (x, y, z) rotated 90 degrees about Y
        for x in (-1.0, 1.0)
        for y in (0.0, 0.7)
        for z in (-0.45, 0.45)
    ]
    size = _bbox_size(
        {
            "bbox_corners": corners,
            # The world-space AABB of the rotated box: 0.9 x 0.7 x 2.0.
            "bbox_aabb": {"min": [-0.45, 0.0, -1.0], "max": [0.45, 0.7, 1.0]},
        },
        None,
        (0.0, 0.0, 0.0),
        quaternion,
    )
    assert size == pytest.approx((2.0, 0.7, 0.9))


def test_partial_upstream_result_is_reported_as_incomplete():
    service = AILayoutService(Settings(ai_layout_service_url="http://ai.test"))
    request = AILayoutGenerateRequest.model_validate(ai_request())
    data = {
        "status": "partial",
        "complete": False,
        "scene_json": {
            "bboxes": [
                {
                    "model_jid": "bed-1",
                    "position": [0, 0, 0],
                    "rotation": [0, 0, 0, 1],
                    "size": [2, 1, 1.6],
                }
            ]
        },
    }
    result = service.normalize(data, request)
    assert result["status"] == "partial"
    assert result["complete"] is False


@pytest.mark.asyncio
async def test_unconfigured_ai_service_isolated_as_unavailable():
    service = AILayoutService(Settings(ai_layout_service_url=""))
    request = AILayoutGenerateRequest.model_validate(ai_request())
    with pytest.raises(AILayoutUnavailable, match="not configured"):
        await service.generate(request)


def test_generated_empty_room_is_a_valid_binary_gltf():
    data = empty_room_glb()
    assert data[:4] == b"glTF"
    assert len(data) > 1000


def test_unity_can_download_the_generated_empty_room(ai_app):
    app, session_factory = ai_app

    async def seed_empty_room():
        async with session_factory() as session:
            session.add(
                Scene(
                    id="demo-ai_empty_room",
                    name="AI blank room",
                    original_filename="AI_empty_room.glb",
                    file_path="planner/public/assets/models/AI_empty_room.glb",
                    status="completed",
                    user_id=None,
                    is_system=True,
                )
            )
            await session.commit()

    with TestClient(app) as client:
        token, _ = register(client, "empty_room_user")
        asyncio.run(seed_empty_room())
        response = client.post(
            "/api/assets/model",
            headers=bearer(token),
            json={"id": "demo-ai_empty_room", "type": "model"},
        )
        assert response.status_code == 200, response.text
        assert response.content[:4] == b"glTF"
