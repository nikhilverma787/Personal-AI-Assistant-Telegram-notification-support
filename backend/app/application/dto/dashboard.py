"""Application DTOs for dashboard summary metrics."""

from __future__ import annotations

from pydantic import BaseModel


class DashboardSummaryDTO(BaseModel):
    """Aggregated counts for the authenticated user's dashboard."""

    tasks_total: int
    tasks_pending: int
    tasks_in_progress: int
    tasks_completed: int
    reminders_scheduled: int
    reminders_delivered: int
    reminders_failed: int
