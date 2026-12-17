"""Application DTOs for authentication and user profile operations."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class RegisterUserInput(BaseModel):
    """Input payload for user registration."""

    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(default="", max_length=120)
    timezone: str = Field(default="UTC", max_length=64)


class LoginUserInput(BaseModel):
    """Input payload for user login."""

    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class UpdateProfileInput(BaseModel):
    """Input payload for updating authenticated user preferences."""

    display_name: str | None = Field(default=None, max_length=120)
    timezone: str | None = Field(default=None, max_length=64)


class UserDTO(BaseModel):
    """Public representation of a user."""

    id: uuid.UUID
    email: str
    display_name: str
    telegram_id: int | None
    timezone: str
    created_at: datetime


class AuthTokenDTO(BaseModel):
    """Authentication response carrying bearer token and user profile."""

    access_token: str
    token_type: str = "bearer"
    user: UserDTO
