"""Track Telegram update processing state and leases.

Revision ID: 0004_telegram_update_lifecycle
Revises: 0003_token_budget_tg
Create Date: 2026-12-17 12:00:00.000000+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_telegram_update_lifecycle"
down_revision: str | Sequence[str] | None = "0003_token_budget_tg"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "telegram_updates",
        sa.Column("status", sa.String(length=24), nullable=False, server_default="completed"),
    )
    op.add_column(
        "telegram_updates",
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "telegram_updates",
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "telegram_updates",
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "telegram_updates",
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute("UPDATE telegram_updates SET claimed_at = received_at, processed_at = received_at")
    op.alter_column("telegram_updates", "claimed_at", nullable=False)
    op.alter_column("telegram_updates", "status", server_default=None)
    op.alter_column("telegram_updates", "attempt_count", server_default=None)


def downgrade() -> None:
    op.drop_column("telegram_updates", "next_attempt_at")
    op.drop_column("telegram_updates", "processed_at")
    op.drop_column("telegram_updates", "claimed_at")
    op.drop_column("telegram_updates", "attempt_count")
    op.drop_column("telegram_updates", "status")
