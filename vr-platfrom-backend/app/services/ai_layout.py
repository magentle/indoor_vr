"""Campus AI layout adapter, parser, and deterministic layout normalizer."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import Settings
from app.schemas.ai_layout import AILayoutGenerateRequest, AIRoomDimensions
from app.websocket.protocol import canonical_transform


class AILayoutError(RuntimeError):
    pass


class AILayoutUnavailable(AILayoutError):
    pass


class AILayoutInvalidResponse(AILayoutError):
    pass


@dataclass(frozen=True)
class FootprintItem:
    x: float
    z: float
    width: float
    depth: float
    yaw: float


def _finite(value: Any, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _json_object_from_text(text: str) -> dict | None:
    decoder = json.JSONDecoder()
    for index, character in enumerate(text):
        if character != "{":
            continue
        try:
            value, _ = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


def _vector3(value: Any, default: tuple[float, float, float]) -> tuple[float, float, float]:
    if isinstance(value, dict):
        return (
            _finite(value.get("x"), default[0]),
            _finite(value.get("y"), default[1]),
            _finite(value.get("z"), default[2]),
        )
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return (
            _finite(value[0], default[0]),
            _finite(value[1], default[1]),
            _finite(value[2], default[2]),
        )
    return default


def _quaternion(value: Any) -> tuple[float, float, float, float]:
    if isinstance(value, dict):
        return (
            _finite(value.get("x"), 0.0),
            _finite(value.get("y"), 0.0),
            _finite(value.get("z"), 0.0),
            _finite(value.get("w"), 1.0),
        )
    if isinstance(value, (list, tuple)) and len(value) >= 4:
        return (
            _finite(value[0], 0.0),
            _finite(value[1], 0.0),
            _finite(value[2], 0.0),
            _finite(value[3], 1.0),
        )
    return (0.0, 0.0, 0.0, 1.0)


def _rotate_vector(
    vector: tuple[float, float, float],
    quaternion: tuple[float, float, float, float],
) -> tuple[float, float, float]:
    """Rotate a vector by a quaternion (Hamilton convention)."""
    vx, vy, vz = vector
    qx, qy, qz, qw = quaternion
    norm = math.sqrt(qx * qx + qy * qy + qz * qz + qw * qw)
    if norm < 1e-9:
        return vector
    qx, qy, qz, qw = qx / norm, qy / norm, qz / norm, qw / norm
    tx = 2.0 * (qy * vz - qz * vy)
    ty = 2.0 * (qz * vx - qx * vz)
    tz = 2.0 * (qx * vy - qy * vx)
    return (
        vx + qw * tx + (qy * tz - qz * ty),
        vy + qw * ty + (qz * tx - qx * tz),
        vz + qw * tz + (qx * ty - qy * tx),
    )


def _size_from_corners(
    corners: Any,
    position: tuple[float, float, float],
    quaternion: tuple[float, float, float, float],
) -> tuple[float, float, float] | None:
    """Recover the furniture's local extents from world-space bbox corners.

    The upstream reports corners already rotated into the room, so they are
    first un-rotated around the item's origin. Without this the placement pass
    would rotate an already-rotated footprint and overestimate it.
    """
    if not isinstance(corners, (list, tuple)) or len(corners) < 2:
        return None
    inverse = (-quaternion[0], -quaternion[1], -quaternion[2], quaternion[3])
    points = []
    for corner in corners:
        if not isinstance(corner, (list, tuple)) or len(corner) < 3:
            return None
        offset = (
            _finite(corner[0], 0.0) - position[0],
            _finite(corner[1], 0.0) - position[1],
            _finite(corner[2], 0.0) - position[2],
        )
        points.append(_rotate_vector(offset, inverse))
    return tuple(
        max(point[axis] for point in points) - min(point[axis] for point in points)
        for axis in range(3)
    )


def _room_dimensions(scene: dict, fallback: AIRoomDimensions) -> AIRoomDimensions:
    width, depth, height = fallback.width, fallback.depth, fallback.height
    bbox = scene.get("room_bbox_aabb")
    if isinstance(bbox, dict):
        minimum = _vector3(bbox.get("min"), (0.0, 0.0, 0.0))
        maximum = _vector3(bbox.get("max"), (0.0, 0.0, 0.0))
        candidate_width = abs(maximum[0] - minimum[0])
        candidate_depth = abs(maximum[2] - minimum[2])
        candidate_height = abs(maximum[1] - minimum[1])
        if candidate_width >= 0.5:
            width = candidate_width
        if candidate_depth >= 0.5:
            depth = candidate_depth
        if candidate_height >= 1.5:
            height = candidate_height

    size = _vector3(scene.get("room_size"), (width, height, depth))
    if not isinstance(bbox, dict):
        width, height, depth = size
    elif size[1] >= 1.5:
        height = size[1]
    return AIRoomDimensions(
        width=min(100.0, max(0.5, width)),
        depth=min(100.0, max(0.5, depth)),
        height=min(20.0, max(1.5, height)),
    )


def _bbox_size(
    raw: dict,
    catalog_size: tuple[float, float, float] | None,
    position: tuple[float, float, float],
    quaternion: tuple[float, float, float, float],
) -> tuple[float, float, float]:
    fallback = (
        tuple(max(0.05, abs(value)) for value in catalog_size)
        if catalog_size
        else (0.8, 0.8, 0.8)
    )
    for key in ("size", "dimensions", "bbox_size", "extent"):
        if key in raw:
            size = _vector3(raw.get(key), fallback)
            return tuple(max(0.05, abs(value)) for value in size)
    # The campus upstream reports a world-space AABB (and its corners) rather
    # than an explicit size, so the footprint has to be derived from those.
    corners = _size_from_corners(raw.get("bbox_corners"), position, quaternion)
    if corners is not None and all(value >= 0.05 for value in corners):
        return corners
    bbox = raw.get("bbox_aabb")
    if not isinstance(bbox, dict):
        bbox = raw.get("bbox")
    if isinstance(bbox, dict):
        minimum = _vector3(bbox.get("min"), (0.0, 0.0, 0.0))
        maximum = _vector3(bbox.get("max"), (0.0, 0.0, 0.0))
        size = tuple(abs(maximum[index] - minimum[index]) for index in range(3))
        if all(value >= 0.05 for value in size):
            return size
    return fallback


def _rotated_size(width: float, depth: float, yaw: float) -> tuple[float, float]:
    cosine, sine = abs(math.cos(yaw)), abs(math.sin(yaw))
    return cosine * width + sine * depth, sine * width + cosine * depth


def _valid_position(
    x: float,
    z: float,
    width: float,
    depth: float,
    yaw: float,
    room: AIRoomDimensions,
    placed: list[FootprintItem],
) -> bool:
    occupied_width, occupied_depth = _rotated_size(width, depth, yaw)
    margin = 0.05
    if occupied_width > room.width - margin * 2 or occupied_depth > room.depth - margin * 2:
        return False
    if abs(x) + occupied_width / 2 > room.width / 2 - margin:
        return False
    if abs(z) + occupied_depth / 2 > room.depth / 2 - margin:
        return False
    for other in placed:
        other_width, other_depth = _rotated_size(
            other.width,
            other.depth,
            other.yaw,
        )
        if (
            abs(x - other.x) < (occupied_width + other_width) / 2 + 0.08
            and abs(z - other.z) < (occupied_depth + other_depth) / 2 + 0.08
        ):
            return False
    return True


def _place(
    preferred_x: float,
    preferred_z: float,
    width: float,
    depth: float,
    yaw: float,
    room: AIRoomDimensions,
    placed: list[FootprintItem],
) -> tuple[float, float] | None:
    occupied_width, occupied_depth = _rotated_size(width, depth, yaw)
    limit_x = max(0.0, room.width / 2 - occupied_width / 2 - 0.05)
    limit_z = max(0.0, room.depth / 2 - occupied_depth / 2 - 0.05)
    preferred = (
        min(limit_x, max(-limit_x, preferred_x)),
        min(limit_z, max(-limit_z, preferred_z)),
    )
    if _valid_position(*preferred, width, depth, yaw, room, placed):
        return preferred

    area = max(0.01, limit_x * 2 * limit_z * 2)
    step = max(0.4, math.sqrt(area / 12000))
    candidates: list[tuple[float, float]] = [(0.0, 0.0)]
    x = -limit_x
    while x <= limit_x + 1e-6:
        z = -limit_z
        while z <= limit_z + 1e-6:
            candidates.append((round(x, 4), round(z, 4)))
            z += step
        x += step
    candidates.sort(
        key=lambda value: (
            (value[0] - preferred[0]) ** 2 + (value[1] - preferred[1]) ** 2,
            value[0],
            value[1],
        )
    )
    for candidate in candidates:
        if _valid_position(*candidate, width, depth, yaw, room, placed):
            return candidate
    return None


class AILayoutService:
    def __init__(self, config: Settings):
        self.config = config

    @property
    def enabled(self) -> bool:
        return bool(self.config.ai_layout_service_url.strip())

    def _url(self) -> str:
        return (
            f"{self.config.ai_layout_service_url.rstrip('/')}"
            f"/{self.config.ai_layout_generate_path.lstrip('/')}"
        )

    async def generate(self, request: AILayoutGenerateRequest) -> dict:
        if not self.enabled:
            raise AILayoutUnavailable("AI layout service is not configured")
        payload: dict[str, Any] = {
            "query": request.query,
            "use_llm": request.use_llm,
            "room_size": {
                "x": request.room.width,
                "y": request.room.height,
                "z": request.room.depth,
            },
            "available_furniture": [
                {"model_id": item.model_id, "name": item.name}
                for item in request.available_furniture
            ],
        }
        if request.conversation_id:
            payload["conversation_id"] = request.conversation_id

        timeout = httpx.Timeout(
            connect=self.config.ai_layout_connect_timeout_seconds,
            read=self.config.ai_layout_response_timeout_seconds,
            write=self.config.ai_layout_connect_timeout_seconds,
            pool=self.config.ai_layout_connect_timeout_seconds,
        )
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.post(self._url(), json=payload)
                if response.status_code == 422:
                    minimal = {"query": request.query}
                    if request.conversation_id:
                        minimal["conversation_id"] = request.conversation_id
                    response = await client.post(self._url(), json=minimal)
                response.raise_for_status()
                data = response.json()
        except httpx.TimeoutException as exc:
            raise AILayoutUnavailable("AI layout service timed out") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise AILayoutUnavailable("AI layout service is unavailable") from exc
        if not isinstance(data, dict):
            raise AILayoutInvalidResponse("AI layout service returned an invalid response")
        return data

    def normalize(
        self,
        data: dict,
        request: AILayoutGenerateRequest,
        *,
        allow_room_resize: bool = True,
        known_model_ids: set[str] | None = None,
    ) -> dict:
        answer_data: dict = {}
        if isinstance(data.get("answer"), str):
            answer_data = _json_object_from_text(data["answer"]) or {}
        scene = data.get("scene_json")
        if not isinstance(scene, dict):
            scene = answer_data.get("scene_json")
        if not isinstance(scene, dict) and isinstance(answer_data.get("bboxes"), list):
            scene = answer_data
        if not isinstance(scene, dict):
            raise AILayoutInvalidResponse("AI response does not contain scene_json")

        raw_bboxes = scene.get("bboxes")
        if not isinstance(raw_bboxes, list):
            raise AILayoutInvalidResponse("AI response does not contain furniture bboxes")
        if len(raw_bboxes) > self.config.ai_layout_max_furniture:
            raise AILayoutInvalidResponse("AI response contains too many furniture items")

        room = _room_dimensions(scene, request.room) if allow_room_resize else request.room
        catalog = {item.model_id: item for item in request.available_furniture}
        # The browser only sends the catalogue pages it happened to load, while
        # the upstream picks from its complete dataset. Validate against the
        # full catalogue when the caller could resolve it.
        allowed_ids = set(catalog) if known_model_ids is None else set(known_model_ids)
        placed: list[FootprintItem] = []
        furniture: list[dict] = []
        skipped: list[str] = []

        for index, raw in enumerate(raw_bboxes):
            if not isinstance(raw, dict):
                skipped.append(f"Item {index + 1}: invalid bbox")
                continue
            model_id = str(raw.get("model_jid") or raw.get("model_id") or "").strip()
            if not model_id:
                skipped.append(f"Item {index + 1}: missing model id")
                continue
            if allowed_ids and model_id not in allowed_ids:
                skipped.append(f"{model_id}: not present in the current furniture catalog")
                continue
            catalog_size = catalog.get(model_id).size if model_id in catalog else None
            source_position = _vector3(raw.get("position"), (0.0, 0.0, 0.0))
            quaternion = _quaternion(raw.get("rotation"))
            size = _bbox_size(raw, catalog_size, source_position, quaternion)

            # AI/Web coordinates use the mirrored X convention. Convert to the
            # current server/Unity room coordinates before canonicalization.
            pos, rot, _ = canonical_transform(
                {"x": -source_position[0], "y": 0.0, "z": source_position[2]},
                {
                    "x": quaternion[0],
                    "y": -quaternion[1],
                    "z": -quaternion[2],
                    "w": quaternion[3],
                },
            )
            yaw = 2.0 * math.atan2(rot["y"], rot["w"])
            target = _place(pos["x"], pos["z"], size[0], size[2], yaw, room, placed)
            if target is None:
                skipped.append(f"{model_id}: no collision-free floor position")
                continue
            placed.append(
                FootprintItem(
                    x=target[0],
                    z=target[1],
                    width=size[0],
                    depth=size[2],
                    yaw=yaw,
                )
            )
            furniture.append(
                {
                    "prefab": model_id,
                    "pos": {"x": target[0], "y": 0.0, "z": target[1]},
                    "rot": rot,
                    "scale": {"x": 1.0, "y": 1.0, "z": 1.0},
                }
            )

        if not furniture:
            raise AILayoutInvalidResponse("AI response contains no usable furniture")
        summary_source = answer_data or data
        decisions = summary_source.get("design_decisions") or []
        if not isinstance(decisions, list):
            decisions = [decisions]
        raw_complete = data.get("complete")
        return {
            "conversation_id": data.get("conversation_id") or answer_data.get("conversation_id"),
            "summary": str(summary_source.get("summary") or ""),
            "design_decisions": [str(item) for item in decisions if str(item).strip()],
            "skipped": skipped,
            "status": str(data.get("status") or ""),
            # The upstream reports `status: "partial"` when its own budget ran
            # out, so surface that instead of pretending the layout is final.
            "complete": True if raw_complete is None else bool(raw_complete),
            "room": room,
            "furniture": furniture,
        }
