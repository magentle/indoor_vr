"""Fast, isolated checks for auth, room permissions, layouts, and WebSockets."""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

import app.models  # noqa: F401 - register every table
from app.api.auth import router as auth_router
from app.api.layout import router as layout_router
from app.api.model_loader import router as model_loader_router
from app.api.room import router as room_router
from app.api.scene import router as scene_router
from app.database import Base, get_session
from app.models.scene import Scene
from app.models.room import Room
from app.models.vr_furniture import VrFurniture
from app.websocket.handler import WsHandler
from app.websocket.manager import ConnectionManager


@pytest.fixture()
def collaboration_app(tmp_path: Path):
    db_path = tmp_path / "collaboration.sqlite3"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", poolclass=NullPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def prepare():
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    asyncio.run(prepare())

    app = FastAPI()
    app.include_router(model_loader_router)
    app.include_router(auth_router)
    app.include_router(room_router)
    app.include_router(layout_router)
    app.include_router(scene_router)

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
    data = response.json()
    return data["token"], data["user"]["id"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def recv_until(ws, message_type: str, limit: int = 12) -> dict:
    """Read frames until `message_type` shows up, skipping presence/pose chatter."""
    for _ in range(limit):
        message = ws.receive_json()
        if message.get("type") == message_type:
            return message
    raise AssertionError(f"no {message_type} frame within {limit} reads")


def test_shared_properties_survive_layout_and_reject_invalid_updates(collaboration_app):
    app, factory = collaboration_app
    with TestClient(app) as client:
        token, owner = register(client, 'properties')
        asyncio.run(seed_scene(factory, 'props-scene', owner))
        room = client.post('/api/rooms', headers=bearer(token), json={'name':'Props', 'scene_id':'props-scene'}).json()
        properties = {'gravity':False, 'upright':False, 'attachment':'free', 'wallSide':'zMax'}
        expected = {**properties, 'lightEnabled': False}
        with client.websocket_connect('/ws') as ws:
            ws.send_json({'type':'join', 'token':token, 'roomId':room['id'], 'clientType':'unity'})
            recv_until(ws, 'presence_full')
            ws.send_json({'type':'create_furniture', 'objectId':'props-chair', 'prefab':'chair'})
            recv_until(ws, 'create_furniture')
            ws.send_json({'type':'drag_update', 'objectId':'props-chair', 'properties':properties,
                          'pos':{'x':0,'y':1,'z':0}, 'rot':{'x':.6,'y':0,'z':0,'w':.8}})
            saved = recv_until(ws, 'drag_update')['payload']
            assert saved['properties'] == expected
            assert saved['rot']['x'] == pytest.approx(.6)
            ws.send_json({'type':'drag_update','objectId':'props-chair','properties':{'gravity':'no'}})
            assert recv_until(ws,'furniture_rollback')['payload']['properties'] == expected
            layout = client.post(f"/api/rooms/{room['id']}/layouts", headers=bearer(token), json={'name':'Property snapshot'}).json()
            assert layout['furniture_data'][0]['properties'] == expected
            applied = client.post(f"/api/layouts/{layout['id']}/apply", headers=bearer(token))
            assert applied.status_code == 200
            snapshot = recv_until(ws,'sync_full')['state'][0]
            assert snapshot['properties'] == expected
            assert snapshot['rot']['x'] == pytest.approx(.6)


def test_checkpoint_rollback_preserves_last_valid_state(collaboration_app):
    app, factory = collaboration_app
    with TestClient(app) as client:
        token, owner = register(client, "checkpoint")
        asyncio.run(seed_scene(factory, "checkpoint-scene", owner))
        room = client.post("/api/rooms", headers=bearer(token),
                           json={"name": "Checkpoints", "scene_id": "checkpoint-scene"}).json()
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "join", "token": token, "roomId": room["id"], "clientType": "web"})
            for _ in range(3):
                ws.receive_json()
            ws.send_json({"type": "create_furniture", "objectId": "checkpoint-chair", "prefab": "chair"})
            ws.receive_json()
            ws.send_json({"type": "drag_start", "objectId": "checkpoint-chair"})
            assert ws.receive_json()["type"] == "furniture_locked"
            # Lease renewal does not publish a transform or increment a version.
            ws.send_json({"type": "drag_keepalive", "objectId": "checkpoint-chair"})
            ws.send_json({"type": "drag_update", "objectId": "checkpoint-chair",
                          "pos": {"x": 1, "y": 0, "z": 2}})
            valid = ws.receive_json()["payload"]
            assert valid["version"] == 2
            for bad in ({"pos": {"x": "NaN", "y": 0, "z": 2}},
                        {"pos": {"x": 1, "y": 999, "z": 2}},
                        {"scale": {"x": 2}}, {"rot": {"x": 0.5}}):
                ws.send_json({"type": "drag_update", "objectId": "checkpoint-chair", **bad})
                response = ws.receive_json()
                assert response["type"] == "furniture_rollback"
                assert response["payload"] == valid
            ws.send_json({"type": "drag_end", "objectId": "checkpoint-chair"})
            assert ws.receive_json()["type"] == "furniture_unlocked"
        items = asyncio.run(furniture_for_room(factory, room["id"]))
        assert (items[0].pos_x, items[0].pos_z, items[0].version) == (1, 2, 2)


def test_prop_height_is_part_of_the_shared_transform(collaboration_app):
    """Preset rooms ship props standing on desks, shelves and rails.

    The shared transform used to be pinned to the floor (pos.y forced to 0),
    which would drop every surface prop of a demo room onto the ground the
    moment it became editable.
    """
    from app.websocket.protocol import canonical_transform, supported_height

    pos, rot, scale = canonical_transform(
        {"x": 1.0, "y": 1.25, "z": -2.0}, {"x": 0, "y": 0, "z": 0, "w": 1}
    )
    assert pos == {"x": 1.0, "y": 1.25, "z": -2.0}
    assert rot == {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}
    assert scale == {"x": 1.0, "y": 1.0, "z": 1.0}
    assert supported_height(0.0) and supported_height(1.25)
    assert not supported_height(999.0)
    assert not supported_height(float("nan"))

    app, factory = collaboration_app
    with TestClient(app) as client:
        token, owner = register(client, "propheight")
        asyncio.run(seed_scene(factory, "height-scene", owner))
        room = client.post("/api/rooms", headers=bearer(token),
                           json={"name": "Heights", "scene_id": "height-scene"}).json()
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "join", "token": token, "roomId": room["id"],
                          "clientType": "unity"})
            for _ in range(3):
                message = ws.receive_json()
                if message.get("type") == "sync_full":
                    assert message["state"] == []  # uploaded scenes carry no props
            ws.send_json({"type": "create_furniture", "objectId": "shelf-book",
                          "prefab": "book", "pos": {"x": 0.5, "y": 1.4, "z": -0.25}})
            created = ws.receive_json()
            assert created["payload"]["pos"] == {"x": 0.5, "y": 1.4, "z": -0.25}
            # A vertical drag persists instead of being rolled back as ungrounded.
            ws.send_json({"type": "drag_start", "objectId": "shelf-book"})
            assert ws.receive_json()["type"] == "furniture_locked"
            ws.send_json({"type": "drag_update", "objectId": "shelf-book",
                          "pos": {"x": 0.5, "y": 2.05, "z": -0.25}})
            moved = ws.receive_json()
            assert moved["type"] == "drag_update"
            assert moved["payload"]["pos"]["y"] == 2.05
        items = asyncio.run(furniture_for_room(factory, room["id"]))
        assert items[0].pos_y == 2.05


def test_lock_keepalive_is_memory_only_and_does_not_steal():
    manager = ConnectionManager(None)
    manager.acquire_lock("room", "chair", "first", 3)
    assert not manager.renew_lock("chair", "second", 3)
    assert manager.renew_lock("chair", "first", 3)
    assert not manager.acquire_lock("room", "chair", "second", 3)[0]


async def seed_scene(session_factory, scene_id: str, owner_id: str) -> None:
    async with session_factory() as session:
        session.add(
            Scene(
                id=scene_id,
                name="Scan shell",
                original_filename="room.glb",
                file_path="uploads/room.glb",
                model_path="models/room.glb",
                status="completed",
                user_id=owner_id,
            )
        )
        await session.commit()


async def seed_system_scene(session_factory, scene_id: str = "demo-Bedroom_girl") -> None:
    async with session_factory() as session:
        session.add(
            Scene(
                id=scene_id,
                name="Bedroom girl",
                original_filename="Bedroom_girl.glb",
                file_path="planner/public/assets/models/Bedroom_girl.glb",
                status="completed",
                user_id=None,
                is_system=True,
                metadata_={"demoId": "Bedroom_girl", "floor": "2F"},
            )
        )
        await session.commit()


async def furniture_for_room(session_factory, room_id: str) -> list[VrFurniture]:
    async with session_factory() as session:
        result = await session.execute(
            select(VrFurniture).where(VrFurniture.room_id == room_id)
        )
        return list(result.scalars().all())


def test_public_room_owner_delete_and_server_authoritative_layout(collaboration_app):
    app, session_factory = collaboration_app
    with TestClient(app) as client:
        owner_token, owner_id = register(client, "owner")
        guest_token, _ = register(client, "guest")
        asyncio.run(seed_scene(session_factory, "scan-1", owner_id))

        created = client.post(
            "/api/rooms",
            headers=bearer(owner_token),
            json={"name": "Public studio", "scene_id": "scan-1"},
        )
        assert created.status_code == 201, created.text
        room_id = created.json()["id"]

        listed = client.get("/api/rooms", headers=bearer(guest_token))
        assert listed.status_code == 200
        assert [room["id"] for room in listed.json()["data"]] == [room_id]

        denied = client.delete(f"/api/rooms/{room_id}", headers=bearer(guest_token))
        assert denied.status_code == 403

        with client.websocket_connect("/ws") as socket:
            socket.send_json(
                {
                    "type": "join",
                    "token": guest_token,
                    "roomId": room_id,
                    "clientType": "web",
                }
            )
            assert socket.receive_json()["type"] == "welcome"
            # Consume sync_full and presence_full in their guaranteed order.
            # The intentionally explicit assertions protect Unity's join contract.
            # create_furniture is then persisted before layout snapshots are saved.
            sync = socket.receive_json()
            assert sync["type"] == "sync_full"
            assert sync["state"] == []
            assert socket.receive_json()["type"] == "presence_full"
            socket.send_json(
                {
                    "type": "create_furniture",
                    "payload": {
                        "objectId": "chair-1",
                        "prefab": "catalog-chair",
                        "pos": {"x": 1, "y": 2, "z": 3},
                        "rot": {"x": 0.2, "y": 0.4, "z": 0.3, "w": 0.8},
                        "scale": {"x": 2, "y": 3, "z": 4},
                    },
                }
            )
            assert socket.receive_json()["type"] == "create_furniture"

        saved = client.post(
            f"/api/rooms/{room_id}/layouts",
            headers=bearer(guest_token),
            json={"name": "Guest layout"},
        )
        assert saved.status_code == 201, saved.text
        layout_id = saved.json()["id"]
        assert saved.json()["furniture_data"][0]["prefab"] == "catalog-chair"
        # Height and the floor-plane position survive verbatim; scale is
        # normalised and rotation is reduced to heading-only.
        assert saved.json()["furniture_data"][0]["pos"] == {"x": 1.0, "y": 2.0, "z": 3.0}
        assert saved.json()["furniture_data"][0]["scale"] == {"x": 1, "y": 1, "z": 1}
        assert saved.json()["furniture_data"][0]["rot"]["x"] == 0
        assert saved.json()["furniture_data"][0]["rot"]["z"] == 0

        # Applying the snapshot produces fresh object IDs and replaces the room state.
        applied = client.post(
            f"/api/layouts/{layout_id}/apply", headers=bearer(owner_token)
        )
        assert applied.status_code == 200, applied.text
        furniture = asyncio.run(furniture_for_room(session_factory, room_id))
        assert len(furniture) == 1
        assert furniture[0].object_id != "chair-1"
        assert furniture[0].prefab_name == "catalog-chair"

        deleted = client.delete(f"/api/rooms/{room_id}", headers=bearer(owner_token))
        assert deleted.status_code == 200
        assert asyncio.run(furniture_for_room(session_factory, room_id)) == []


def test_system_demo_scene_is_shared_read_only_and_can_create_room(
    collaboration_app,
    monkeypatch,
    tmp_path: Path,
):
    app, session_factory = collaboration_app
    demo_file = tmp_path / "Bedroom_girl.glb"
    demo_file.write_bytes(b"glTF-demo")
    monkeypatch.setattr(
        "app.api.model_loader._local_asset_path",
        lambda scene, asset_type: demo_file if scene.is_system and asset_type == "model" else None,
    )

    with TestClient(app) as client:
        owner_token, owner_id = register(client, "scene_owner")
        guest_token, guest_id = register(client, "scene_guest")
        asyncio.run(seed_scene(session_factory, "private-scan", owner_id))
        asyncio.run(seed_system_scene(session_factory))

        listed = client.get("/api/scenes", headers=bearer(guest_token))
        assert listed.status_code == 200, listed.text
        assert [scene["id"] for scene in listed.json()] == ["demo-Bedroom_girl"]
        assert listed.json()[0]["isSystem"] is True
        assert listed.json()[0]["metadata"]["floor"] == "2F"

        denied_private = client.post(
            "/api/rooms",
            headers=bearer(guest_token),
            json={"name": "Not allowed", "scene_id": "private-scan"},
        )
        assert denied_private.status_code == 403

        created = client.post(
            "/api/rooms",
            headers=bearer(guest_token),
            json={"name": "Demo room", "scene_id": "demo-Bedroom_girl"},
        )
        assert created.status_code == 201, created.text
        room = created.json()
        assert room["created_by"] == guest_id
        assert room["is_system"] is False
        assert room["scene_is_system"] is True

        model = client.post(
            "/api/assets/model",
            headers=bearer(guest_token),
            json={"id": "demo-Bedroom_girl", "type": "model"},
        )
        assert model.status_code == 200, model.text
        assert model.content == b"glTF-demo"

        protected = client.delete(
            "/api/scene/demo-Bedroom_girl",
            headers=bearer(guest_token),
        )
        assert protected.status_code == 403

        deleted_room = client.delete(
            f"/api/rooms/{room['id']}",
            headers=bearer(guest_token),
        )
        assert deleted_room.status_code == 200
        still_available = client.get(
            "/api/scene/demo-Bedroom_girl",
            headers=bearer(owner_token),
        )
        assert still_available.status_code == 200
        assert still_available.json()["isSystem"] is True


def test_websocket_room_sync_presence_and_first_actor_lock(collaboration_app):
    app, session_factory = collaboration_app
    with TestClient(app) as client:
        token_a, owner_id = register(client, "alice")
        token_b, _ = register(client, "bob")
        asyncio.run(seed_scene(session_factory, "scan-ws", owner_id))
        room = client.post(
            "/api/rooms",
            headers=bearer(token_a),
            json={"name": "Shared room", "scene_id": "scan-ws"},
        ).json()

        with client.websocket_connect("/ws") as web, client.websocket_connect("/ws") as unity:
            web.send_json(
                {"type": "join", "token": token_a, "roomId": room["id"], "clientType": "web"}
            )
            assert [web.receive_json()["type"] for _ in range(3)] == [
                "welcome", "sync_full", "presence_full"
            ]

            unity.send_json(
                {"type": "join", "token": token_b, "roomId": room["id"], "clientType": "unity"}
            )
            assert [unity.receive_json()["type"] for _ in range(3)] == [
                "welcome", "sync_full", "presence_full"
            ]
            assert web.receive_json()["type"] == "user_online"

            web.send_json(
                {
                    "type": "create_furniture",
                    "objectId": "desk-1",
                    "prefab": "catalog-desk",
                    "pos": {"x": 2, "y": 9, "z": -3},
                    "rot": {"x": 0.2, "y": 0.4, "z": 0.3, "w": 0.8},
                    "scale": {"x": 2, "y": 2, "z": 2},
                }
            )
            web_created = web.receive_json()
            unity_created = unity.receive_json()
            assert web_created["type"] == "create_furniture"
            assert unity_created == web_created
            authoritative = unity_created["payload"]
            # The fixture asks for y=9 on purpose: height is a real coordinate
            # (props stand on desks and shelves), while scale is still
            # normalised and rotation reduced to heading-only.
            assert authoritative["pos"] == {"x": 2.0, "y": 9.0, "z": -3.0}
            assert authoritative["scale"] == {"x": 1.0, "y": 1.0, "z": 1.0}
            assert authoritative["rot"]["x"] == 0.0
            assert authoritative["rot"]["z"] == 0.0

            web.send_json({"type": "drag_start", "objectId": "desk-1"})
            assert web.receive_json()["type"] == "furniture_locked"
            assert unity.receive_json()["type"] == "furniture_locked"

            unity.send_json({"type": "drag_start", "objectId": "desk-1"})
            locked = unity.receive_json()
            assert locked["type"] == "error"
            assert locked["code"] == "furniture_locked"

            web.send_json({"type": "drag_end", "objectId": "desk-1"})
            assert web.receive_json()["type"] == "furniture_unlocked"
            assert unity.receive_json()["type"] == "furniture_unlocked"

            unity.send_json({"type": "drag_start", "objectId": "desk-1"})
            assert web.receive_json()["type"] == "furniture_locked"
            assert unity.receive_json()["type"] == "furniture_locked"


def test_demo_room_publishes_baked_props_as_editable_furniture(collaboration_app):
    """A room created from a demo scene must expose the shell's baked props."""
    app, session_factory = collaboration_app
    with TestClient(app) as client:
        token, _ = register(client, "demoseed")
        asyncio.run(seed_system_scene(session_factory))

        created = client.post(
            "/api/rooms",
            headers=bearer(token),
            json={"name": "Demo bedroom", "scene_id": "demo-Bedroom_girl"},
        )
        assert created.status_code == 201, created.text
        room_id = created.json()["id"]

        items = asyncio.run(furniture_for_room(session_factory, room_id))
        catalogue = asyncio.run(demo_catalogue_units("Bedroom_girl"))
        assert len(items) == len(catalogue)
        assert len(items) > 0

        ids = {item.object_id for item in items}
        assert len(ids) == len(items)  # vr_furniture.object_id is unique
        assert all(identifier.startswith(f"demo:{room_id}:") for identifier in ids)
        # Clients only receive objectId + prefab, so the shell node locator
        # travels in prefab_name: "demopart:<scene>:<child-index path>".
        assert all(
            item.prefab_name.startswith("demopart:Bedroom_girl:") for item in items
        )
        paths = [item.prefab_name.split(":", 2)[2] for item in items]
        assert len(set(paths)) == len(paths)  # one shell node per row
        assert len({item.prefab_name for item in items}) == len(items)
        # Poses come from the GLB so props start where the shell draws them.
        assert any(item.pos_y > 0.3 for item in items)  # props on desks/shelves
        assert all(item.version == 1 for item in items)

        # Idempotent: a second seed pass never duplicates or resets a layout.
        with TestClient(app) as second:
            assert second.get("/api/rooms", headers=bearer(token)).status_code == 200
        again = client.post(
            "/api/rooms",
            headers=bearer(token),
            json={"name": "Demo bedroom 2", "scene_id": "demo-Bedroom_girl"},
        )
        other_room = again.json()["id"]
        other_items = asyncio.run(furniture_for_room(session_factory, other_room))
        assert {i.object_id for i in other_items} == {
            identifier.replace(f"demo:{room_id}:", f"demo:{other_room}:")
            for identifier in ids
        }
        # Two rooms built from one demo scene point at the same shell nodes.
        assert {i.prefab_name for i in other_items} == {
            item.prefab_name for item in items
        }


def test_demo_room_sync_full_exposes_shell_node_locators(collaboration_app):
    """The join snapshot must tell clients which shell node to detach.

    `objectId` and `prefab` are the only furniture fields on the wire, so the
    RoomWorkspace client can only rebuild a demo prop when `prefab` carries the
    "demopart:<scene>:<path>" locator.
    """
    app, session_factory = collaboration_app
    with TestClient(app) as client:
        token, _ = register(client, "demowire")
        asyncio.run(seed_system_scene(session_factory))
        room = client.post(
            "/api/rooms",
            headers=bearer(token),
            json={"name": "Demo wire", "scene_id": "demo-Bedroom_girl"},
        ).json()

        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "join", "token": token, "roomId": room["id"], "clientType": "unity"})
            state = []
            demo = None
            for _ in range(3):
                message = ws.receive_json()
                if message.get("type") == "sync_full":
                    state = message["state"]
                    demo = message.get("demo")

        catalogue = asyncio.run(demo_catalogue_units("Bedroom_girl"))
        assert len(state) == len(catalogue) > 0
        assert all(item["prefab"].startswith("demopart:Bedroom_girl:") for item in state)
        assert all(item["objectId"].startswith(f"demo:{room['id']}:") for item in state)
        # A shell node is claimed by exactly one row.
        assert len({item["prefab"] for item in state}) == len(state)

        # The snapshot also carries the scene's *whole* baked set, so a client
        # can hide props that no longer have a row — the GLB never changes.
        assert demo is not None
        assert demo["sceneId"] == "Bedroom_girl"
        assert {item["prefab"] for item in state} <= set(demo["locators"])
        assert len(set(demo["locators"])) == len(demo["locators"])
        # Part ownership travels as data, so it is not tied to any one scene:
        # every owner and every part must itself be a locator the clients hide.
        for owner, owned in demo["parts"].items():
            assert owner in demo["locators"]
            assert owned
            for part in owned:
                assert part in demo["locators"]
        # Bedroom_girl exports a wardrobe with two separate door nodes, so the
        # shell advertises more locators than the scene has furniture rows.
        assert len(demo["locators"]) > len(state)


def test_legacy_demo_room_keeps_original_baked_furniture(collaboration_app):
    """Pre-seed rooms must not receive the new hide-all instruction."""
    app, session_factory = collaboration_app
    with TestClient(app) as client:
        token, _ = register(client, "legacydemo")
        asyncio.run(seed_system_scene(session_factory))
        room = client.post(
            "/api/rooms", headers=bearer(token),
            json={"name": "Legacy bedroom", "scene_id": "demo-Bedroom_girl"},
        ).json()

        async def make_legacy():
            async with session_factory() as session:
                await session.execute(delete(VrFurniture).where(VrFurniture.room_id == room["id"]))
                legacy = await session.get(Room, room["id"])
                legacy.demo_furniture_initialized = False
                await session.commit()

        asyncio.run(make_legacy())
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "join", "token": token, "roomId": room["id"], "clientType": "unity"})
            snapshot = recv_until(ws, "sync_full")
            assert snapshot["state"] == []
            assert "demo" not in snapshot


def test_initialized_demo_room_keeps_deletions_when_empty(collaboration_app):
    """An empty edited room is distinct from an untouched legacy room."""
    app, session_factory = collaboration_app
    with TestClient(app) as client:
        token, _ = register(client, "emptydemo")
        asyncio.run(seed_system_scene(session_factory))
        room = client.post(
            "/api/rooms", headers=bearer(token),
            json={"name": "Cleared bedroom", "scene_id": "demo-Bedroom_girl"},
        ).json()

        async def clear_demo():
            async with session_factory() as session:
                await session.execute(delete(VrFurniture).where(VrFurniture.room_id == room["id"]))
                await session.commit()

        asyncio.run(clear_demo())
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "join", "token": token, "roomId": room["id"], "clientType": "unity"})
            snapshot = recv_until(ws, "sync_full")
            assert snapshot["state"] == []
            assert snapshot["demo"]["sceneId"] == "Bedroom_girl"
            assert snapshot["demo"]["locators"]


def test_deleted_demo_prop_stays_hidden_in_later_snapshots(collaboration_app):
    """Deleting a baked prop only removes its row, so the shell set still lists it.

    A client hides every `demopart:` locator in `demo.locators` and re-creates
    only the ones present in `state`; that is what keeps a deleted prop gone for
    whoever joins afterwards.
    """
    app, session_factory = collaboration_app
    with TestClient(app) as client:
        token, _ = register(client, "demodelete")
        asyncio.run(seed_system_scene(session_factory))
        room = client.post(
            "/api/rooms",
            headers=bearer(token),
            json={"name": "Demo delete", "scene_id": "demo-Bedroom_girl"},
        ).json()
        room_id = room["id"]

        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "join", "token": token, "roomId": room_id, "clientType": "web"})
            first = recv_until(ws, "sync_full")
            assert first["demo"]["sceneId"] == "Bedroom_girl"
            baked = set(first["demo"]["locators"])
            victim = first["state"][0]
            assert victim["prefab"] in baked

            ws.send_json({"type": "drag_start", "objectId": victim["objectId"]})
            assert recv_until(ws, "furniture_locked")["objectId"] == victim["objectId"]
            ws.send_json({"type": "delete_furniture", "objectId": victim["objectId"]})
            removed = recv_until(ws, "delete_furniture")
            assert removed["payload"]["objectId"] == victim["objectId"]
            assert removed["from"]

        # Rejoin: the row is gone but the shell still advertises the locator.
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "join", "token": token, "roomId": room_id, "clientType": "web"})
            message = recv_until(ws, "sync_full")
            assert set(message["demo"]["locators"]) == baked
            assert victim["objectId"] not in {item["objectId"] for item in message["state"]}
            # One row per catalogue unit — attached parts are not rows of their
            # own, they only add entries to the shell's locator set.
            units = asyncio.run(demo_catalogue_units("Bedroom_girl"))
            assert len(message["state"]) == len(units) - 1
            assert len(baked) > len(units)



def test_demo_node_locator_helpers():
    from app.services.demo_furniture import is_demo_locator, node_locator, parse_object_id

    assert node_locator("Kitchen", {"nodePath": "0.4.1"}) == "demopart:Kitchen:0.4.1"
    assert node_locator("Kitchen", {"prefab": "demopart:Kitchen:9"}) == "demopart:Kitchen:9"
    assert is_demo_locator("demopart:Kitchen:0") is True
    assert is_demo_locator("demo:room-1:Chair") is False
    assert is_demo_locator(None) is False
    # The parts of a unit resolve through their own locators.
    catalogue_parts = [
        p for unit in asyncio.run(demo_catalogue_units("Bathroom_downstairs"))
        for p in unit.get("parts", [])
    ]
    assert catalogue_parts  # this scene really does export parts as siblings
    assert all(p["prefab"].startswith("demopart:Bathroom_downstairs:") for p in catalogue_parts)
    assert parse_object_id("demopart:Kitchen:0") is None


def test_demo_shell_payload_carries_locators_and_part_ownership():
    """Clients cannot infer part ownership from names, so it travels as data.

    `Workdesk` / `Workdesk_extension` and `Plate` / `Plate_set` are separate
    props that share a name prefix; a name-based rule would swallow them.
    """
    from app.services.demo_furniture import shell_payload

    payload = shell_payload("Bathroom_downstairs")
    assert payload is not None
    assert payload["sceneId"] == "Bathroom_downstairs"
    assert payload["parts"]

    owners = list(payload["parts"])
    assert len(owners) == 1
    assert owners[0].startswith("demopart:Bathroom_downstairs:")
    # Every part is also a locator of its own, so the shell hides it too.
    for owned in payload["parts"].values():
        assert owned
        for locator in owned:
            assert locator in payload["locators"]
    assert len(set(payload["locators"])) == len(payload["locators"])

    units = asyncio.run(demo_catalogue_units("Bathroom_downstairs"))
    # One locator per unit, plus the extra ones for the attached parts.
    assert len(payload["locators"]) == len(units) + sum(
        len(u.get("parts", [])) for u in units
    )

    # Office now explicitly groups supported props, without name heuristics.
    clean = shell_payload("Office")
    assert clean is not None
    assert "demopart:Office:0.1.101" in clean["parts"]["demopart:Office:0.1.94"]
    assert "demopart:Office:0.1.35" not in clean["parts"]["demopart:Office:0.1.94"]
    assert shell_payload("ai_empty_room") is None
    assert shell_payload(None) is None



def test_demo_object_id_helpers():
    from app.services.demo_furniture import object_id, parse_object_id

    identifier = object_id("room-1", "Bed_twin (1)")
    assert identifier == "demo:room-1:Bed_twin (1)"
    assert parse_object_id(identifier) == "Bed_twin (1)"
    assert parse_object_id("demo:room-1:Jar_G#2") == "Jar_G#2"
    assert parse_object_id("catalogue-chair") is None
    assert parse_object_id("demo:room-1") is None


async def demo_catalogue_units(demo_id: str) -> list[dict]:
    from app.services.demo_furniture import demo_units

    return demo_units(demo_id)


def test_office_upgrade_delete_and_old_layout_compatibility(collaboration_app):
    from app.models.layout import Layout
    from app.services.room_furniture import replace_room_furniture
    app, factory = collaboration_app
    with TestClient(app) as client:
        token, owner = register(client, "officegroups")

        async def prepare():
            async with factory() as session:
                session.add(Scene(id="demo-Office", name="Office", original_filename="Office.glb",
                                  file_path="Office.glb", status="completed", is_system=True,
                                  metadata_={"demoId": "Office"}))
                session.add(Room(id="office-old", name="Office", scene_id="demo-Office",
                                 created_by=owner, demo_furniture_initialized=True))
                # Layout-applied rows have UUID ids, not the seed's demo: ids.
                session.add_all([
                    VrFurniture(object_id="saved-desk", room_id="office-old", prefab_name="demopart:Office:0.1.94", pos_x=1.25),
                    VrFurniture(object_id="saved-monitor", room_id="office-old", prefab_name="demopart:Office:0.1.101"),
                    VrFurniture(object_id="user-chair", room_id="office-old", prefab_name="catalogue-chair"),
                ])
                await session.commit()
        asyncio.run(prepare())
        join = {"type": "join", "token": token, "roomId": "office-old", "clientType": "unity"}
        with client.websocket_connect("/ws") as vr, client.websocket_connect("/ws") as web:
            vr.send_json(join)
            snapshot = recv_until(vr, "sync_full")
            assert {x["objectId"] for x in snapshot["state"]} == {"saved-desk", "user-chair"}
            assert next(x for x in snapshot["state"] if x["objectId"] == "saved-desk")["pos"]["x"] == 1.25
            web.send_json({**join, "clientType": "web"})
            assert recv_until(web, "sync_full")["state"] == snapshot["state"]
            vr.send_json({"type": "drag_start", "objectId": "saved-desk"})
            recv_until(vr, "furniture_locked")
            web.send_json({"type": "delete_furniture", "objectId": "saved-desk"})
            assert recv_until(web, "error")["code"] == "furniture_locked"
            vr.send_json({"type": "delete_furniture", "objectId": "saved-desk"})
            assert recv_until(vr, "delete_furniture")["payload"]["objectId"] == "saved-desk"
            assert recv_until(web, "delete_furniture")["payload"]["objectId"] == "saved-desk"
        with client.websocket_connect("/ws") as ws:
            ws.send_json(join)
            snapshot = recv_until(ws, "sync_full")
            assert [x["objectId"] for x in snapshot["state"]] == ["user-chair"]
            assert "demopart:Office:0.1.101" in snapshot["demo"]["locators"]

        async def check_backup_and_restore():
            async with factory() as session:
                backups = (await session.execute(select(Layout))).scalars().all()
                assert len(backups) == 1  # idempotent joins
                assert len(backups[0].furniture_data) == 3
                restored = await replace_room_furniture(session, room_id="office-old", user_id=owner,
                                                        furniture=backups[0].furniture_data)
                assert {x.prefab_name for x in restored} == {"demopart:Office:0.1.94", "catalogue-chair"}
                assert next(x for x in restored if x.prefab_name.startswith("demopart:")).pos_x == 1.25
        asyncio.run(check_backup_and_restore())


def test_legacy_office_initializes_groups_only_once(collaboration_app):
    app, factory = collaboration_app
    with TestClient(app) as client:
        token, owner = register(client, "officelegacy")
        async def prepare():
            async with factory() as session:
                session.add(Scene(id="demo-Office", name="Office", original_filename="Office.glb",
                                  file_path="Office.glb", status="completed", is_system=True,
                                  metadata_={"demoId": "Office"}))
                session.add(Room(id="office-legacy", name="Office", scene_id="demo-Office",
                                 created_by=owner, demo_furniture_initialized=False))
                await session.commit()
        asyncio.run(prepare())
        for _ in range(2):
            with client.websocket_connect("/ws") as ws:
                ws.send_json({"type": "join", "token": token, "roomId": "office-legacy", "clientType": "unity"})
                assert len(recv_until(ws, "sync_full")["state"]) == 8
                ws.send_json({"type": "create_furniture", "prefab": "demopart:Office:0.1.101"})
                assert recv_until(ws, "error")["code"] == "grouped_prop"


def test_reseeding_reconciles_stale_demo_rows(collaboration_app):
    """A regenerated catalogue has to repair rooms seeded from the old one.

    Both the locator and the unit keys are derived from the GLB by the offline
    build, so a reshuffle of the model rewrites them.  Re-running the seeder
    must drop units that vanished, re-point the ones that survived, and leave
    the user's own work — an arranged pose, a prefab they placed themselves —
    exactly as it was.
    """
    from app.services.demo_furniture import node_locator, seed_demo_furniture

    app, session_factory = collaboration_app
    with TestClient(app) as client:
        token, user_id = register(client, "demoreseed")
        asyncio.run(seed_system_scene(session_factory))
        room = client.post(
            "/api/rooms",
            headers=bearer(token),
            json={"name": "Demo reseed", "scene_id": "demo-Bedroom_girl"},
        ).json()
        room_id = room["id"]

        units = asyncio.run(demo_catalogue_units("Bedroom_girl"))
        unit = units[0]
        unit_key = unit["unitKey"]
        current = node_locator("Bedroom_girl", unit)
        stale = "demopart:Bedroom_girl:0.5"
        assert current != stale  # the scene is built from 0.1.* nodes now
        assert len(asyncio.run(furniture_for_room(session_factory, room_id))) == len(units)

        async def tamper() -> None:
            async with session_factory() as session:
                edited = (
                    await session.execute(
                        select(VrFurniture).where(
                            VrFurniture.object_id == f"demo:{room_id}:{unit_key}"
                        )
                    )
                ).scalar_one()
                # A pose the user arranged, on a row carrying the locator the
                # catalogue had when the room was created.
                edited.pos_x = 12.5
                edited.prefab_name = stale
                session.add_all(
                    [
                        # A unit the regenerated catalogue no longer contains.
                        VrFurniture(
                            object_id=f"demo:{room_id}:Ghost_prop",
                            room_id=room_id,
                            created_by=user_id,
                            prefab_name="demopart:Bedroom_girl:9.9",
                            version=1,
                        ),
                        # Furniture the user placed from the catalogue.
                        VrFurniture(
                            object_id="catalogue-sofa-1",
                            room_id=room_id,
                            created_by=user_id,
                            prefab_name="Chair_1",
                            version=1,
                        ),
                    ]
                )
                await session.commit()

        asyncio.run(tamper())

        async def reseed() -> int:
            async with session_factory() as session:
                scene = (
                    await session.execute(
                        select(Scene).where(Scene.id == "demo-Bedroom_girl")
                    )
                ).scalar_one()
                added = await seed_demo_furniture(
                    session, room_id=room_id, scene=scene, created_by=user_id
                )
                await session.commit()
                return added

        assert asyncio.run(reseed()) == 0

        after = {
            row.object_id: row
            for row in asyncio.run(furniture_for_room(session_factory, room_id))
        }
        # The vanished unit is pruned; the user's own prefab is not.
        assert f"demo:{room_id}:Ghost_prop" not in after
        assert "catalogue-sofa-1" in after
        surviving = after[f"demo:{room_id}:{unit_key}"]
        # The row now resolves against the current shell...
        assert surviving.prefab_name == current
        # ...without losing the pose the user gave it.
        assert surviving.pos_x == 12.5
        assert len(after) == len(units) + 1
