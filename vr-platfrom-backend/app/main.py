"""FastAPI application factory.

Middleware order: error handler → CORS → routes → static files
"""
import logging
import mimetypes

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager

from app.api.router import api_router
from app.api.model_loader import router as model_loader_router
from app.websocket.manager import ConnectionManager
from app.websocket.handler import WsHandler
from app.database import async_session
from app.config import settings
from app.schema_guard import ensure_schema_current

logger = logging.getLogger(__name__)

# Windows' registry commonly maps .js/.mjs to "text/plain", which makes
# browsers reject ES module scripts under strict MIME checking. Register the
# correct types explicitly so the bundled Planner is served consistently on
# every platform (mimetypes reads the registry on Windows).
for _extension, _mime_type in {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".json": "application/json",
    ".map": "application/json",
    ".svg": "image/svg+xml",
    ".wasm": "application/wasm",
    ".glb": "model/gltf-binary",
    ".gltf": "model/gltf+json",
}.items():
    mimetypes.add_type(_mime_type, _extension)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/shutdown events."""
    if settings.deployment_mode == "production":
        from scripts.deployment import validate_settings
        errors = validate_settings(settings)
        if errors:
            raise RuntimeError("Invalid deployment configuration: " + "; ".join(errors))
    # create_all only creates a fresh development schema; it never upgrades
    # existing tables. The guarded automatic migration below upgrades them.
    from app.database import engine, Base
    import app.models  # noqa: F401 — register all models
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # All entry points (start.py, direct uvicorn and services) upgrade before serving.
    import asyncio
    from scripts.migrate import auto_migrate
    await asyncio.to_thread(auto_migrate)

    # Fail fast: create_all never adds columns to existing tables, so a database
    # left behind by an unapplied migration would otherwise boot fine and only
    # explode later on a business path. Raise here instead (SchemaMismatchError)
    # so the process exits non-zero with an actionable reason.
    await ensure_schema_current(engine)

    print(f"[Server] VR Platform Backend running on http://{settings.host}:{settings.port}")
    print(f"[Server] WebSocket available on ws://{settings.host}:{settings.port}")
    yield
    # Shutdown: online connections are ephemeral, furniture is persistent.
    async with async_session() as session:
        from sqlalchemy import text
        await session.execute(text("DELETE FROM vr_users"))
        await session.commit()
    print("[Server] Shutdown complete")


def create_app() -> FastAPI:
    app = FastAPI(
        title="VR Platform Backend",
        version="2.0.0",
        lifespan=lifespan,
    )

    # ---- Global error handler ----
    @app.exception_handler(Exception)
    async def global_error_handler(request: Request, exc: Exception):
        # The response body is deliberately opaque, so the traceback has to be
        # logged here or a 500 becomes undiagnosable from the client side.
        logger.exception(
            "Unhandled error on %s %s", request.method, request.url.path
        )
        return JSONResponse(
            status_code=500,
            content={"error": "Internal server error"},
        )

    # ---- WebSocket ----
    manager = ConnectionManager(async_session)
    handler = WsHandler(manager, async_session)
    app.state.ws_manager = manager

    # The retired WebGL player used to share the root path. Only /ws is served now.
    app.router.add_websocket_route("/ws", handler.handle_client)

    # ---- Routes (order matters!) ----
    # 1. Non-prefixed routes (Unity client depends on exact /load_model, /load_texture paths)
    app.include_router(model_loader_router)

    # 2. /api prefixed routes
    app.include_router(api_router)

    # 3. Integrated Web planner (same origin as HTTP and WebSocket APIs)
    import os
    planner_dir = settings.planner_dist_dir
    if os.path.isdir(planner_dir):
        app.mount(
            "/planner",
            StaticFiles(directory=planner_dir, html=True),
            name="planner",
        )

    return app


app = create_app()
