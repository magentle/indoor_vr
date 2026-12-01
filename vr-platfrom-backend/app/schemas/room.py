from pydantic import BaseModel, Field
from datetime import datetime


class RoomCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    scene_id: str = Field(..., min_length=1, max_length=36)


class RoomResponse(BaseModel):
    id: str
    name: str
    scene_id: str | None = None
    created_by: str | None = None
    is_active: bool
    is_system: bool = False
    scene_name: str | None = None
    scene_is_system: bool = False
    online_count: int = 0
    # Persisted floor plan of a procedurally drawn room (the AI blank room).
    # NULL means the room was never resized; clients apply their own defaults.
    room_width: float | None = None
    room_depth: float | None = None
    room_height: float | None = None
    created_at: datetime
    updated_at: datetime
