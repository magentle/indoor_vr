"""Request and response schemas for server-mediated AI room layouts."""
from pydantic import BaseModel, Field


class AIRoomDimensions(BaseModel):
    width: float = Field(default=6.0, ge=0.5, le=100.0)
    depth: float = Field(default=6.0, ge=0.5, le=100.0)
    height: float = Field(default=2.8, ge=1.5, le=20.0)


class AIFurnitureSummary(BaseModel):
    model_id: str = Field(min_length=1, max_length=255)
    name: str = Field(default="", max_length=255)
    size: tuple[float, float, float] | None = None


class AILayoutGenerateRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = Field(default=None, max_length=255)
    use_llm: bool = True
    room: AIRoomDimensions = Field(default_factory=AIRoomDimensions)
    available_furniture: list[AIFurnitureSummary] = Field(
        default_factory=list,
        max_length=1000,
    )


class AILayoutGenerateResponse(BaseModel):
    conversation_id: str | None = None
    summary: str = ""
    design_decisions: list[str] = Field(default_factory=list)
    skipped: list[str] = Field(default_factory=list)
    furniture_count: int
    room: AIRoomDimensions
    # "" and True for older upstream builds that do not report progress.
    status: str = ""
    complete: bool = True
