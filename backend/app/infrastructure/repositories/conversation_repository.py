"""SQLAlchemy implementation of ConversationRepository."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.conversations.entities import Channel, Conversation, Message, MessageRole
from app.infrastructure.database.models import ConversationModel, MessageModel


def _conv_to_domain(model: ConversationModel) -> Conversation:
    return Conversation(
        id=model.id,
        user_id=model.user_id,
        channel=Channel(model.channel),
        title=model.title,
        pending_confirmation=list(model.pending_confirmation)
        if model.pending_confirmation
        else None,
        created_at=model.created_at,
    )


def _msg_to_domain(model: MessageModel) -> Message:
    return Message(
        id=model.id,
        conversation_id=model.conversation_id,
        role=MessageRole(model.role),
        content=model.content,
        created_at=model.created_at,
    )


class SqlAlchemyConversationRepository:
    """PostgreSQL-backed conversation and message repository."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_or_create_for_channel(
        self,
        *,
        user_id: uuid.UUID,
        channel: Channel,
        conversation_id: uuid.UUID | None = None,
        reuse_channel_thread: bool = False,
    ) -> Conversation:
        if conversation_id is not None:
            existing = await self.get_by_id_for_user(conversation_id, user_id)
            if existing is not None:
                return existing

        if reuse_channel_thread:
            stmt = (
                select(ConversationModel)
                .where(
                    ConversationModel.user_id == user_id,
                    ConversationModel.channel == channel.value,
                )
                .order_by(ConversationModel.created_at.desc())
                .limit(1)
            )
            latest = await self._session.scalar(stmt)
            if latest is not None:
                return _conv_to_domain(latest)

        model = ConversationModel(
            id=uuid.uuid4(),
            user_id=user_id,
            channel=channel.value,
            title=f"{channel.value.capitalize()} Conversation",
        )
        self._session.add(model)
        await self._session.flush()
        return _conv_to_domain(model)

    async def set_pending_confirmation(
        self,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
        pending_calls: list[dict[str, object]] | None,
    ) -> None:
        stmt = select(ConversationModel).where(
            ConversationModel.id == conversation_id,
            ConversationModel.user_id == user_id,
        )
        model = await self._session.scalar(stmt)
        if model is None:
            return
        model.pending_confirmation = list(pending_calls) if pending_calls else None
        await self._session.flush()

    async def get_by_id_for_user(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID
    ) -> Conversation | None:
        stmt = select(ConversationModel).where(
            ConversationModel.id == conversation_id,
            ConversationModel.user_id == user_id,
        )
        model = await self._session.scalar(stmt)
        return _conv_to_domain(model) if model else None

    async def list_for_user(self, user_id: uuid.UUID, *, limit: int = 50) -> Sequence[Conversation]:
        stmt = (
            select(ConversationModel)
            .where(ConversationModel.user_id == user_id)
            .order_by(ConversationModel.created_at.desc())
            .limit(limit)
        )
        result = await self._session.scalars(stmt)
        return [_conv_to_domain(row) for row in result.all()]

    async def add_message(self, message: Message) -> Message:
        model = MessageModel(
            id=message.id,
            conversation_id=message.conversation_id,
            role=message.role.value,
            content=message.content,
            created_at=message.created_at,
        )
        self._session.add(model)
        await self._session.flush()
        return _msg_to_domain(model)

    async def list_messages(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID, *, limit: int = 50
    ) -> Sequence[Message]:
        stmt = (
            select(MessageModel)
            .join(ConversationModel, ConversationModel.id == MessageModel.conversation_id)
            .where(
                MessageModel.conversation_id == conversation_id,
                ConversationModel.user_id == user_id,
            )
            .order_by(MessageModel.created_at.desc())
            .limit(limit)
        )
        result = await self._session.scalars(stmt)
        return [_msg_to_domain(row) for row in reversed(result.all())]
