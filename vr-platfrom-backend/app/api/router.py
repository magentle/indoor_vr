"""Aggregate all API route modules under /api prefix."""
from fastapi import APIRouter
from app.api.health import router as health_router
from app.api.auth import router as auth_router
from app.api.upload import router as upload_router
from app.api.scene import router as scene_router
from app.api.furniture import router as furniture_router
from app.api.room import router as room_router
from app.api.layout import router as layout_router
from app.api.ai_layout import router as ai_layout_router
from app.api.demo_catalogue import router as demo_catalogue_router

api_router = APIRouter()

api_router.include_router(health_router, tags=["health"])
api_router.include_router(auth_router, tags=["auth"])
api_router.include_router(scene_router, tags=["scenes"])
api_router.include_router(upload_router, tags=["upload"])
api_router.include_router(furniture_router, tags=["furniture"])
api_router.include_router(room_router, tags=["rooms"])
api_router.include_router(layout_router, tags=["layouts"])
api_router.include_router(ai_layout_router, tags=["ai-layout"])
api_router.include_router(demo_catalogue_router, tags=["demo-catalogue"])
