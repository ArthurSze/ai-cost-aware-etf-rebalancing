"""Health endpoint."""
from __future__ import annotations

from fastapi import APIRouter

from backend.app.core.config import APP_NAME, APP_VERSION, STAGE
from backend.app.core.responses import ok

router = APIRouter(tags=["system"])


@router.get("/api/health")
def health() -> dict:
    return ok(
        {
            "status": "healthy",
            "app": APP_NAME,
            "version": APP_VERSION,
            "stage": STAGE,
            "timestamp": None,  # populated by middleware in later stages if needed
        },
        message="Service is up.",
    )
