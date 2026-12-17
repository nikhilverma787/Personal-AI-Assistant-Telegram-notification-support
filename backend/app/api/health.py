"""Liveness and readiness health endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from app.core.config import Settings
from app.core.dependencies import get_app_settings, get_database_manager
from app.infrastructure.database.session import DatabaseManager

health_router = APIRouter(prefix="/health", tags=["health"])


class LivenessResponse(BaseModel):
    """Response payload for liveness probe."""

    status: Literal["ok"]
    service: str
    environment: str


class ReadinessChecks(BaseModel):
    """Individual dependency readiness statuses."""

    database: Literal["ok", "error"]


class ReadinessResponse(BaseModel):
    """Response payload for readiness probe."""

    status: Literal["ready", "not_ready"]
    checks: ReadinessChecks


@health_router.get("/live", response_model=LivenessResponse)
async def liveness(
    settings: Settings = Depends(get_app_settings),
) -> LivenessResponse:
    """Confirm the FastAPI process is running and responsive."""
    return LivenessResponse(
        status="ok",
        service=settings.app_name,
        environment=settings.app_env,
    )


@health_router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse}},
)
async def readiness(
    response: Response,
    db_manager: DatabaseManager = Depends(get_database_manager),
) -> ReadinessResponse:
    """Verify required backing services (PostgreSQL) are reachable."""
    db_ok = await db_manager.check_health()
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse(
            status="not_ready",
            checks=ReadinessChecks(database="error"),
        )
    return ReadinessResponse(
        status="ready",
        checks=ReadinessChecks(database="ok"),
    )
