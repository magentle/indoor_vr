"""Health check response schema."""
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str = "ok"
    uptime: float
    timestamp: int
