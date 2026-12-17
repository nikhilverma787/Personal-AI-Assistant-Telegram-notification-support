"""Authentication and user profile application services."""

from __future__ import annotations

import uuid

from app.application.dto.auth import (
    AuthTokenDTO,
    LoginUserInput,
    RegisterUserInput,
    UpdateProfileInput,
    UserDTO,
)
from app.application.interfaces.repositories import UnitOfWork
from app.core.config import Settings
from app.core.exceptions import ConflictError, PermissionDeniedError, ResourceNotFoundError
from app.core.security import create_access_token, hash_password, verify_password
from app.domain.users.entities import User


def _user_to_dto(user: User) -> UserDTO:
    return UserDTO(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        telegram_id=user.telegram_id,
        timezone=user.timezone,
        created_at=user.created_at,
    )


class AuthService:
    """Handles user registration, credential login, and profile preferences."""

    def __init__(self, uow: UnitOfWork, settings: Settings) -> None:
        self._uow = uow
        self._settings = settings

    def _issue_token(self, user: User) -> AuthTokenDTO:
        token = create_access_token(
            subject=str(user.id),
            secret_key=self._settings.secret_key.get_secret_value(),
            algorithm=self._settings.jwt_algorithm,
            expires_minutes=self._settings.jwt_access_token_expire_minutes,
        )
        return AuthTokenDTO(access_token=token, user=_user_to_dto(user))

    async def register(self, payload: RegisterUserInput) -> AuthTokenDTO:
        """Create a new user account and issue a bearer token."""
        async with self._uow:
            existing = await self._uow.users.get_by_email(payload.email)
            if existing is not None:
                raise ConflictError("An account with this email already exists.")

            user = User(
                id=uuid.uuid4(),
                email=payload.email,
                password_hash=hash_password(payload.password),
                display_name=payload.display_name,
                timezone=payload.timezone,
            )
            created = await self._uow.users.create(user)
            await self._uow.commit()
        return self._issue_token(created)

    async def login(self, payload: LoginUserInput) -> AuthTokenDTO:
        """Verify email/password credentials and return a bearer token."""
        async with self._uow:
            user = await self._uow.users.get_by_email(payload.email)
            if user is None or not verify_password(payload.password, user.password_hash):
                raise PermissionDeniedError("Invalid email or password.")
        return self._issue_token(user)

    async def get_profile(self, user_id: uuid.UUID) -> UserDTO:
        """Fetch the authenticated user's profile."""
        async with self._uow:
            user = await self._uow.users.get_by_id(user_id)
            if user is None:
                raise ResourceNotFoundError("User account not found.")
        return _user_to_dto(user)

    async def update_profile(self, user_id: uuid.UUID, payload: UpdateProfileInput) -> UserDTO:
        """Update display name or IANA timezone for the authenticated user."""
        async with self._uow:
            user = await self._uow.users.get_by_id(user_id)
            if user is None:
                raise ResourceNotFoundError("User account not found.")
            user.update_profile(
                display_name=payload.display_name,
                timezone=payload.timezone,
            )
            updated = await self._uow.users.update(user)
            await self._uow.commit()
        return _user_to_dto(updated)
