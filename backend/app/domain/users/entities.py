"""User domain entity and timezone validation value object."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.domain.exceptions import DomainValidationError


def validate_timezone(timezone_name: str) -> str:
    """Validate an IANA timezone name and return its normalized string."""
    cleaned = timezone_name.strip()
    if not cleaned:
        raise DomainValidationError("Timezone must not be empty.")
    try:
        ZoneInfo(cleaned)
    except ZoneInfoNotFoundError as exc:
        raise DomainValidationError(f"Unsupported timezone: '{cleaned}'.") from exc
    return cleaned


def validate_email(email: str) -> str:
    """Validate and normalize an email address."""
    cleaned = email.strip().lower()
    if not cleaned or "@" not in cleaned or "." not in cleaned.split("@", 1)[-1]:
        raise DomainValidationError("A valid email address is required.")
    return cleaned


@dataclass(slots=True)
class User:
    """Authenticated user aggregate root."""

    id: uuid.UUID
    email: str
    password_hash: str
    display_name: str = ""
    telegram_id: int | None = None
    timezone: str = "UTC"
    created_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))

    def __post_init__(self) -> None:
        self.email = validate_email(self.email)
        self.timezone = validate_timezone(self.timezone)
        self.display_name = self.display_name.strip()

    def update_profile(
        self,
        *,
        display_name: str | None = None,
        timezone: str | None = None,
    ) -> None:
        """Update mutable user profile attributes while enforcing invariants."""
        if display_name is not None:
            self.display_name = display_name.strip()
        if timezone is not None:
            self.timezone = validate_timezone(timezone)
        self.updated_at = datetime.now(tz=UTC)

    def link_telegram(self, telegram_id: int) -> None:
        """Bind a Telegram numeric user ID to this account."""
        if telegram_id <= 0:
            raise DomainValidationError("Telegram ID must be a positive integer.")
        self.telegram_id = telegram_id
        self.updated_at = datetime.now(tz=UTC)
