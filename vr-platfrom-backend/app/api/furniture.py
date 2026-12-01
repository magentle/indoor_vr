"""Authenticated campus furniture catalog proxy."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.config import settings
from app.middleware.auth import get_current_user
from app.schemas.furniture import FurnitureListResponse
from app.services.furniture_proxy import FurnitureProxy, FurnitureServiceUnavailable

router = APIRouter()
furniture_proxy = FurnitureProxy(settings)


@router.get("/api/furniture/list", response_model=FurnitureListResponse)
async def furniture_list(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    user: dict = Depends(get_current_user),
):
    del user
    try:
        payload = await furniture_proxy.fetch_catalog(page, page_size)
    except FurnitureServiceUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    server_url = str(request.base_url).rstrip("/")
    for item in payload["data"]:
        item["server_url"] = server_url
        item["image"] = f"{server_url}{item['image']}"
    return payload
