"""POST /api/demo/catalogue/reload — pick up a replaced demo catalogue.

The catalogue is generated offline by `scripts/build_demo_furniture_manifest.py`
and shipped next to the code, and the service memoises it for the lifetime of
the process. Two consequences this endpoint exists to fix:

* a manifest deployed by an upgrade would otherwise only take effect after a
  restart, which is easy to forget and impossible to confirm from outside;
* a *broken* manifest now fails loudly (see `DemoCatalogueError`) instead of
  degrading to an empty catalogue, so operators need a way to re-read the file
  after fixing it, without restarting.

The response reports what was actually read rather than a bare 200, so the call
doubles as a deployment check.
"""
import time

from fastapi import APIRouter, Depends, HTTPException, status

from app.middleware.auth import get_current_user
from app.services.demo_furniture import (
    DemoCatalogueError,
    catalogue_summary,
    reload_catalogue,
)

router = APIRouter()


@router.post("/api/demo/catalogue/reload")
async def reload_demo_catalogue(user: dict = Depends(get_current_user)):
    del user  # any signed-in user may re-read a file the server already ships
    try:
        catalogue = reload_catalogue()
    except DemoCatalogueError as exc:
        # 503, not 500: the file is missing or malformed, which is a deployment
        # state the caller can fix, and the detail is the actual diagnosis.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return {
        "ok": True,
        **catalogue_summary(catalogue),
        "reloadedAt": int(time.time() * 1000),
    }
