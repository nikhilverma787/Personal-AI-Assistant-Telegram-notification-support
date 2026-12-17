"""Dashboard aggregation REST endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.application.dto.auth import UserDTO
from app.application.dto.dashboard import DashboardSummaryDTO
from app.application.services.dashboard_service import DashboardService
from app.core.dependencies import get_current_user, get_dashboard_service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardSummaryDTO)
async def get_dashboard_summary(
    current_user: UserDTO = Depends(get_current_user),
    dashboard_service: DashboardService = Depends(get_dashboard_service),
) -> DashboardSummaryDTO:
    """Return task and reminder summary metrics for the authenticated user."""
    return await dashboard_service.get_summary(current_user.id)
