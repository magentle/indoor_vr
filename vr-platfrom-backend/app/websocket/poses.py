"""Ephemeral, room-local tracked poses. Never persisted as furniture."""
import math


def normalize_pose(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("pose must be an object")

    def part(value):
        if not isinstance(value, dict):
            raise ValueError("head pose is required")
        p, q = value.get("pos"), value.get("rot")
        if not isinstance(p, dict) or not isinstance(q, dict):
            raise ValueError("pos and rot are required")
        def number(obj, key):
            v = obj.get(key)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                raise ValueError("pose values must be finite numbers")
            return float(v)
        pos = {k: number(p, k) for k in "xyz"}
        rot = {k: number(q, k) for k in "xyzw"}
        if any(abs(v) > 10000 for v in pos.values()):
            raise ValueError("pose outside supported coordinate range")
        length = math.sqrt(sum(v*v for v in rot.values()))
        if not math.isfinite(length) or length < 1e-6:
            raise ValueError("invalid quaternion")
        return {"pos": pos, "rot": {k: v/length for k, v in rot.items()}}

    return {"head": part(payload.get("head")),
            "left": part(payload["left"]) if payload.get("left") is not None else None,
            "right": part(payload["right"]) if payload.get("right") is not None else None}
