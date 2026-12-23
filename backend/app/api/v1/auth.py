"""Authentication and profile routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.application.dto.auth import (
    AuthTokenDTO,
    LoginUserInput,
    RegisterUserInput,
    UpdateProfileInput,
    UserDTO,
)
from app.application.dto.telegram import TelegramLinkCodeDTO
from app.application.services.auth_service import AuthService
from app.application.services.telegram_service import TelegramService
from app.core.dependencies import get_auth_service, get_current_user, get_telegram_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=AuthTokenDTO,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    payload: RegisterUserInput,
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthTokenDTO:
    """Register a new user account."""
    return await auth_service.register(payload)


@router.post("/login", response_model=AuthTokenDTO)
async def login(
    payload: LoginUserInput,
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthTokenDTO:
    """Sign in with email and password."""
    return await auth_service.login(payload)


@router.get("/me", response_model=UserDTO)
async def get_me(current_user: UserDTO = Depends(get_current_user)) -> UserDTO:
    """Return the authenticated user's profile."""
    return current_user


@router.patch("/me", response_model=UserDTO)
async def update_me(
    payload: UpdateProfileInput,
    current_user: UserDTO = Depends(get_current_user),
    auth_service: AuthService = Depends(get_auth_service),
) -> UserDTO:
    """Update display name or timezone for the authenticated user."""
    return await auth_service.update_profile(current_user.id, payload)


@router.post("/telegram-link-code", response_model=TelegramLinkCodeDTO)
async def create_telegram_link_code(
    current_user: UserDTO = Depends(get_current_user),
    telegram_service: TelegramService = Depends(get_telegram_service),
) -> TelegramLinkCodeDTO:
    """Generate a one-time code to link the user's Telegram account."""
    return await telegram_service.generate_link_code(current_user.id)


@router.post("/telegram-link-sync", response_model=UserDTO)
async def sync_telegram_link(
    current_user: UserDTO = Depends(get_current_user),
    telegram_service: TelegramService = Depends(get_telegram_service),
) -> UserDTO:
    """Refresh the linked profile through webhook processing or local polling fallback."""
    return await telegram_service.sync_link_from_updates(current_user.id)
