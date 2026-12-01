from pydantic import BaseModel, Field
from datetime import datetime


class LayoutSaveRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = None


class LayoutResponse(BaseModel):
    id: str
    room_id: str
    name: str
    description: str | None = None
    furniture_data: list[dict]
    created_by: str
    created_at: datetime
    updated_at: datetime


class LayoutUpdateRequest(BaseModel):
    name: str | None = None
    description: str | None = None
