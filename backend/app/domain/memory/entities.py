"""User-authorised memory domain models."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.domain.exceptions import DomainPermissionError, DomainValidationError


@dataclass(slots=True)
class Memory:
    """Explicitly user-authorised persistent preference or memory."""

    id: uuid.UUID
    user_id: uuid.UUID
    category: str
    content: str
    consent_metadata: dict[str, Any]
    embedding: list[float] | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))

    def __post_init__(self) -> None:
        cleaned_cat = self.category.strip().lower()
        cleaned_content = self.content.strip()
        if not cleaned_cat:
            raise DomainValidationError("Memory category must not be empty.")
        if not cleaned_content:
            raise DomainValidationError("Memory content must not be empty.")
        if not bool(self.consent_metadata.get("consented")):
            raise DomainPermissionError("Explicit user consent is required before saving a memory.")
        self.category = cleaned_cat
        self.content = cleaned_content
