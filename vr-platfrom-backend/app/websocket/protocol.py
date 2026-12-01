"""Shared WebSocket payload conversion and canonical furniture transforms."""
import math

from app.models.vr_furniture import VrFurniture
from app.services.furniture_properties import read_properties

# Furniture may legitimately stand on other furniture: the bundled demo rooms
# ship props on desks, shelves and rails, so height is a real coordinate rather
# than a constant. It still has to stay inside any conceivable room.
MIN_HEIGHT = -1.0
MAX_HEIGHT = 50.0


def _finite(value, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def supported_height(value: float) -> bool:
    return math.isfinite(value) and MIN_HEIGHT <= value <= MAX_HEIGHT


def canonical_transform(pos: dict | None, rot: dict | None, upright: bool = True) -> tuple[dict, dict, dict]:
    """Return the authoritative furniture transform.

    Room coordinates are Unity coordinates. Furniture is unit-scaled, keeps its
    floor-plane position and its height, and is reduced to heading-only rotation
    so Web and VR cannot write mutually incompatible transforms.
    """
    pos = pos if isinstance(pos, dict) else {}
    rot = rot if isinstance(rot, dict) else {}
    canonical_pos = {
        "x": _finite(pos.get("x"), 0.0),
        "y": min(max(_finite(pos.get("y"), 0.0), MIN_HEIGHT), MAX_HEIGHT),
        "z": _finite(pos.get("z"), 0.0),
    }

    x = _finite(rot.get("x"), 0.0)
    y = _finite(rot.get("y"), 0.0)
    z = _finite(rot.get("z"), 0.0)
    w = _finite(rot.get("w"), 1.0)
    length = math.sqrt(x * x + y * y + z * z + w * w)
    if length < 1e-8:
        x = y = z = 0.0
        w = 1.0
    else:
        x, y, z, w = x / length, y / length, z / length, w / length

    # Project the rotated forward vector onto the floor and rebuild a pure
    # Unity Y-axis quaternion. This retains heading while removing tilt.
    forward_x = 2.0 * (x * z + w * y)
    forward_z = 1.0 - 2.0 * (x * x + y * y)
    yaw = math.atan2(forward_x, forward_z)
    half_yaw = yaw * 0.5
    canonical_rot = {
        "x": 0.0,
        "y": math.sin(half_yaw),
        "z": 0.0,
        "w": math.cos(half_yaw),
    }
    if not upright:
        canonical_rot = {"x": x, "y": y, "z": z, "w": w}
    return canonical_pos, canonical_rot, {"x": 1.0, "y": 1.0, "z": 1.0}


def canonical_item_transform(item: VrFurniture) -> tuple[dict, dict, dict]:
    return canonical_transform(
        {"x": item.pos_x, "y": item.pos_y, "z": item.pos_z},
        {"x": item.rot_x, "y": item.rot_y, "z": item.rot_z, "w": item.rot_w},
        read_properties(item)['upright'],
    )


def nested_furniture(item: VrFurniture) -> dict:
    pos, rot, scale = canonical_item_transform(item)
    return {
        "objectId": item.object_id,
        "prefab": item.prefab_name,
        "pos": pos,
        "rot": rot,
        "scale": scale,
        "version": item.version,
        "properties": read_properties(item),
    }


def extract_payload(message: dict) -> dict:
    payload = message.get("payload")
    return payload if isinstance(payload, dict) else message


def vector(payload: dict, nested_name: str, flat_prefix: str, defaults: dict) -> dict:
    nested = payload.get(nested_name)
    if isinstance(nested, dict):
        return {key: nested.get(key, value) for key, value in defaults.items()}
    return {
        key: payload.get(f"{flat_prefix}_{key}", value)
        for key, value in defaults.items()
    }
