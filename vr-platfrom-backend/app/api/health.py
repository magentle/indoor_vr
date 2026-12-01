"""GET /api/health — server health check."""
import time
from fastapi import APIRouter
from app.schemas.health import HealthResponse

router = APIRouter()

_start_time = time.time()


@router.get("/api/health", response_model=HealthResponse)
async def health():
    return {
        "status": "ok",
        "uptime": time.time() - _start_time,
        "timestamp": int(time.time() * 1000),
    }


@router.get("/api/ready")
async def ready():
    """Database readiness, not optional campus service availability."""
    from app.database import async_session
    from sqlalchemy import text
    from fastapi.responses import JSONResponse
    try:
        async with async_session() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "not_ready"}, status_code=503)
    return {"status": "ready"}
