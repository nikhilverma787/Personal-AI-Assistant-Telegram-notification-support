"""SQLAlchemy implementation of UserRepository."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.users.entities import User
from app.infrastructure.database.models import UserModel


def _to_domain(model: UserModel) -> User:
    return User(
        id=model.id,
        email=model.email,
        password_hash=model.password_hash,
        display_name=model.display_name,
        telegram_id=model.telegram_id,
        timezone=model.timezone,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyUserRepository:
    """PostgreSQL-backed user repository."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        stmt = select(UserModel).where(UserModel.id == user_id)
        model = await self._session.scalar(stmt)
        return _to_domain(model) if model else None

    async def get_by_ids(self, user_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, User]:
        if not user_ids:
            return {}
        stmt = select(UserModel).where(UserModel.id.in_(list(set(user_ids))))
        rows = (await self._session.scalars(stmt)).all()
        return {row.id: _to_domain(row) for row in rows}

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(UserModel).where(UserModel.email == email.strip().lower())
        model = await self._session.scalar(stmt)
        return _to_domain(model) if model else None

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        stmt = select(UserModel).where(UserModel.telegram_id == telegram_id)
        model = await self._session.scalar(stmt)
        return _to_domain(model) if model else None

    async def create(self, user: User) -> User:
        model = UserModel(
            id=user.id,
            email=user.email,
            password_hash=user.password_hash,
            display_name=user.display_name,
            telegram_id=user.telegram_id,
            timezone=user.timezone,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )
        self._session.add(model)
        await self._session.flush()
        return _to_domain(model)

    async def update(self, user: User) -> User:
        stmt = select(UserModel).where(UserModel.id == user.id)
        model = await self._session.scalar(stmt)
        if model is None:
            return user
        model.email = user.email
        model.password_hash = user.password_hash
        model.display_name = user.display_name
        model.telegram_id = user.telegram_id
        model.timezone = user.timezone
        model.updated_at = user.updated_at
        await self._session.flush()
        return _to_domain(model)
