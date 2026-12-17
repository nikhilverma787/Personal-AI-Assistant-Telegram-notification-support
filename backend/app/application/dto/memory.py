"""Application DTOs for memory operations."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class SaveMemoryInput(BaseModel):
    """Input payload for saving a user-authorised memory."""

    category: str = Field(min_length=1, max_length=64)
    content: str = Field(min_length=1, max_length=4000)
    consent_metadata: dict[str, Any] = Field(
        default_factory=lambda: {"consented": True, "source": "user_explicit"}
    )


class MemoryDTO(BaseModel):
    """Output DTO for a persisted memory."""

    id: uuid.UUID
    user_id: uuid.UUID
    category: str
    content: str
    consent_metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime
