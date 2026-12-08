from __future__ import annotations

import sys

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health(settings: Settings = Depends(get_settings)) -> dict:
    return {
        "status": "ok",
        "app": settings.app_name,
        "python": sys.version.split()[0],
        "artifacts_dir": str(settings.artifacts_dir),
    }
