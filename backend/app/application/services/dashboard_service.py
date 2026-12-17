"""Dashboard aggregation service."""

from __future__ import annotations

import uuid

from app.application.dto.dashboard import DashboardSummaryDTO
from app.application.interfaces.repositories import UnitOfWork


class DashboardService:
    """Computes summary metrics for an authenticated user."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def get_summary(self, user_id: uuid.UUID) -> DashboardSummaryDTO:
        """Return task and reminder status counts for the dashboard."""
        async with self._uow:
            task_counts = await self._uow.tasks.count_by_status_for_user(user_id)
            reminder_counts = await self._uow.reminders.count_by_status_for_user(user_id)

        pending = task_counts.get("pending", 0)
        in_progress = task_counts.get("in_progress", 0)
        completed = task_counts.get("completed", 0)
        cancelled = task_counts.get("cancelled", 0)

        scheduled = reminder_counts.get("scheduled", 0) + reminder_counts.get("processing", 0)
        delivered = reminder_counts.get("delivered", 0)
        failed = reminder_counts.get("retryable_failure", 0) + reminder_counts.get(
            "permanent_failure", 0
        )

        return DashboardSummaryDTO(
            tasks_total=pending + in_progress + completed + cancelled,
            tasks_pending=pending,
            tasks_in_progress=in_progress,
            tasks_completed=completed,
            reminders_scheduled=scheduled,
            reminders_delivered=delivered,
            reminders_failed=failed,
        )
