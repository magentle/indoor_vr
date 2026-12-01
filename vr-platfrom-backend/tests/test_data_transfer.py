from pathlib import Path

import pytest
from sqlalchemy import create_engine, select, func

import app.models
from app.database import Base
from scripts.data_transfer import export_bundle, import_bundle, safe_path, equivalent


def test_float32_roundtrip_does_not_conflict():
    assert equivalent(5.400000095367432, 5.4)
    assert not equivalent(5.4, 5.41)
    assert not equivalent(None, 5.4)


@pytest.fixture
def databases(tmp_path):
    source = create_engine("sqlite://")
    target = create_engine("sqlite://")
    Base.metadata.create_all(source)
    Base.metadata.create_all(target)
    a = tmp_path / "source"
    b = tmp_path / "target"
    asset = "planner/public/assets/models/Unit.glb"
    for root in (a, b):
        (root / asset).parent.mkdir(parents=True)
        (root / asset).write_bytes(b"glTF-unit-model")
    cached = a / "cache/furniture/model.glb"
    cached.parent.mkdir(parents=True)
    cached.write_bytes(b"glTF-cached-model")
    with source.begin() as connection:
        connection.execute(Base.metadata.tables["accounts"].insert(), {
            "id": "owner", "username": "owner", "email": "owner@example.test", "password_hash": "private-hash"})
        connection.execute(Base.metadata.tables["scenes"].insert(), {
            "id": "demo-unit", "name": "Unit", "original_filename": "Unit.glb",
            "file_path": asset, "status": "completed", "is_system": True})
        connection.execute(Base.metadata.tables["rooms"].insert(), [
            {"id": "active", "name": "Active", "scene_id": "demo-unit", "created_by": "owner", "is_active": True},
            {"id": "inactive", "name": "Inactive", "scene_id": "demo-unit", "created_by": "owner", "is_active": False}])
        connection.execute(Base.metadata.tables["vr_furniture"].insert(), {
            "object_id": "unit", "room_id": "active", "created_by": "owner", "prefab_name": "chair"})
        connection.execute(Base.metadata.tables["layouts"].insert(), {
            "id": "layout", "room_id": "active", "created_by": "owner", "name": "Layout", "furniture_data": []})
    bundle = tmp_path / "private.zip"
    export_bundle(source, a, bundle)
    yield target, b, bundle
    source.dispose()
    target.dispose()


def count(engine, table):
    with engine.connect() as connection:
        return connection.scalar(select(func.count()).select_from(Base.metadata.tables[table]))


def test_dry_run_idempotent_and_inactive_excluded(databases):
    target, root, bundle = databases
    import_bundle(target, root, bundle)
    assert count(target, "rooms") == 0
    assert not (root / "cache/furniture/model.glb").exists()
    import_bundle(target, root, bundle, apply=True)
    import_bundle(target, root, bundle, apply=True)
    assert count(target, "rooms") == count(target, "accounts") == count(target, "vr_furniture") == 1
    assert count(target, "layouts") == 1
    assert (root / "cache/furniture/model.glb").read_bytes() == b"glTF-cached-model"


def test_conflict_does_not_overwrite(databases):
    target, root, bundle = databases
    import_bundle(target, root, bundle, apply=True)
    room = Base.metadata.tables["rooms"]
    with target.begin() as connection:
        connection.execute(room.update().values(name="Destination edit"))
    with pytest.raises(RuntimeError, match="conflict"):
        import_bundle(target, root, bundle, apply=True)
    with target.connect() as connection:
        assert connection.scalar(select(room.c.name)) == "Destination edit"


@pytest.mark.parametrize("relative", ["../outside", "/absolute", "C:/outside", "cache/../../outside", "cache\\outside"])
def test_no_path_escape(tmp_path, relative):
    with pytest.raises(ValueError):
        safe_path(tmp_path, relative)
