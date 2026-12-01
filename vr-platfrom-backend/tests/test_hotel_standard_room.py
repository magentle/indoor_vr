"""The hotel sample is one lightweight shared shell, not baked furniture."""
import json
from pathlib import Path
import struct

from scripts.migrate import SYSTEM_DEMO_SCENES, apply_hotel_standard_scene_migration


ROOT = Path(__file__).resolve().parent.parent
ASSET = ROOT / "planner/public/assets/models/Hotel_standard.glb"


def read_glb_json():
    data = ASSET.read_bytes()
    assert data[:4] == b"glTF"
    json_size = struct.unpack_from("<I", data, 12)[0]
    return data, json.loads(data[20:20 + json_size])


def test_hotel_sample_is_small_complete_and_furniture_free():
    data, gltf = read_glb_json()
    assert len(data) < 250_000  # Cheap enough for Quest over a hotspot.
    names = {node.get("name") for node in gltf["nodes"]}
    assert {"__RoomFrameMin", "__RoomFrameMax", "Ceiling_Matte_Plane"} <= names
    assert {f"Wall_WallIn_{side}" for side in ("North", "South", "East", "West")} <= names
    assert "Wall_Door_Leaf" in names
    assert "Wall_Window_Daylight" in names
    assert any(name and name.startswith("Floor_") for name in names)
    assert not any(name and name.startswith("demopart:") for name in names)
    assert len(gltf["meshes"]) < 40
    frame = {node["name"]: node["translation"] for node in gltf["nodes"]
             if node.get("name", "").startswith("__RoomFrame")}
    assert sorted((frame["__RoomFrameMin"][0], frame["__RoomFrameMax"][0])) == [-3, 3]
    assert abs(frame["__RoomFrameMax"][1] - 2.8) < .001


def test_hotel_registration_only_inserts_its_own_scene():
    assert sum(demo_id == "Hotel_standard" for demo_id, *_ in SYSTEM_DEMO_SCENES) == 1

    class Cursor:
        def __init__(self):
            self.calls = []

        def execute(self, statement, params):
            self.calls.append((statement, params))

    cursor = Cursor()
    apply_hotel_standard_scene_migration(cursor)
    assert len(cursor.calls) == 1
    statement, params = cursor.calls[0]
    assert "ON DUPLICATE KEY UPDATE id=id" in statement
    assert params[0] == "demo-Hotel_standard"
    assert params[3] == "planner/public/assets/models/Hotel_standard.glb"
