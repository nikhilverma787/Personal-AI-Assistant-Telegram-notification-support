"""Telegram webhook orchestration, account linking, and update deduplication."""

from __future__ import annotations

import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from app.application.dto.auth import UserDTO
from app.application.dto.chat import ChatRequestInput
from app.application.dto.telegram import (
    TelegramLinkCodeDTO,
    TelegramPollResultDTO,
    TelegramWebhookResultDTO,
    TelegramWebhookUpdate,
)
from app.application.interfaces.repositories import UnitOfWork
from app.application.interfaces.telegram import TelegramClient
from app.application.services.assistant_service import AssistantService
from app.core.exceptions import (
    ResourceNotFoundError,
    TelegramDeliveryError,
    ValidationError,
)
from app.domain.conversations.entities import Channel

logger = logging.getLogger("app.telegram.service")
MAX_UPDATE_ATTEMPTS = 5


class TelegramService:
    """Coordinates Telegram webhook updates, account linking, and assistant replies."""

    def __init__(
        self,
        *,
        uow: UnitOfWork,
        telegram_client: TelegramClient,
        assistant_service: AssistantService,
    ) -> None:
        self._uow = uow
        self._telegram_client = telegram_client
        self._assistant_service = assistant_service

    async def generate_link_code(self, user_id: uuid.UUID) -> TelegramLinkCodeDTO:
        """Create a single-use 10-minute code for linking a Telegram account."""
        code = f"LINK-{secrets.token_hex(4).upper()}"
        expires_at = datetime.now(tz=UTC) + timedelta(minutes=10)
        async with self._uow:
            await self._uow.telegram.create_link_code(
                code=code,
                user_id=user_id,
                expires_at=expires_at,
            )
            await self._uow.commit()
        return TelegramLinkCodeDTO(code=code, expires_at=expires_at)

    async def _safe_send(self, *, chat_id: int, text: str) -> None:
        try:
            await self._telegram_client.send_message(chat_id=chat_id, text=text)
        except TelegramDeliveryError as exc:
            logger.warning(
                "Failed sending Telegram response",
                extra={"chat_id": chat_id, "error_code": exc.code, "details": exc.details},
            )

    async def handle_webhook_update(
        self, update: TelegramWebhookUpdate
    ) -> TelegramWebhookResultDTO:
        """Claim an update, process it, then persist success or make it retryable."""
        tg_user_id = (
            update.message.from_user.id if update.message and update.message.from_user else None
        )
        now = datetime.now(tz=UTC)

        async with self._uow:
            claimed = await self._uow.telegram.claim_update(
                update_id=update.update_id,
                telegram_user_id=tg_user_id,
                now=now,
                max_attempts=MAX_UPDATE_ATTEMPTS,
            )
            await self._uow.commit()

        if not claimed:
            async with self._uow:
                update_status = await self._uow.telegram.get_update_status(
                    update_id=update.update_id
                )
            waiting_to_retry = update_status in {"processing", "failed"}
            return TelegramWebhookResultDTO(
                status="retry_later" if waiting_to_retry else "duplicate_ignored",
                detail=(
                    f"Update {update.update_id} is not ready to retry yet."
                    if waiting_to_retry
                    else f"Update {update.update_id} is already terminal."
                ),
            )

        try:
            outcome = await self._process_webhook_update(update)
        except Exception:
            async with self._uow:
                final_failure = await self._uow.telegram.fail_update(
                    update_id=update.update_id,
                    failed_at=datetime.now(tz=UTC),
                    max_attempts=MAX_UPDATE_ATTEMPTS,
                )
                await self._uow.commit()
            if final_failure and update.message is not None:
                await self._safe_send(
                    chat_id=update.message.chat.id,
                    text=(
                        "Sorry, I couldn't process that message after several attempts. "
                        "Please try again."
                    ),
                )
            raise

        async with self._uow:
            if outcome.status == "error":
                final_failure = await self._uow.telegram.fail_update(
                    update_id=update.update_id,
                    failed_at=datetime.now(tz=UTC),
                    max_attempts=MAX_UPDATE_ATTEMPTS,
                )
            else:
                final_failure = False
                await self._uow.telegram.complete_update(
                    update_id=update.update_id,
                    processed_at=datetime.now(tz=UTC),
                )
            await self._uow.commit()
        if final_failure:
            if update.message is not None:
                await self._safe_send(
                    chat_id=update.message.chat.id,
                    text=(
                        "Sorry, I couldn't process that message after several attempts. "
                        "Please try again."
                    ),
                )
            return TelegramWebhookResultDTO(
                status="failed_final",
                detail=f"Update {update.update_id} reached the retry limit.",
            )
        return outcome

    async def _process_webhook_update(
        self, update: TelegramWebhookUpdate
    ) -> TelegramWebhookResultDTO:
        """Resolve and handle the update after its durable processing claim."""
        tg_user_id = (
            update.message.from_user.id if update.message and update.message.from_user else None
        )

        raw_text = update.message.text if update.message is not None else None
        if update.message is None or not raw_text or not raw_text.strip() or tg_user_id is None:
            return TelegramWebhookResultDTO(status="ignored", detail="No text message payload.")

        chat_id = update.message.chat.id
        text = raw_text.strip()
        if len(text) > 4000:
            await self._safe_send(
                chat_id=chat_id,
                text="Your message is a bit too long (max 4,000 characters). Please split it up.",
            )
            return TelegramWebhookResultDTO(
                status="ignored", detail="Message exceeds length limit."
            )

        if text == "/link" or text.startswith("/link "):
            parts = text.split(maxsplit=1)
            code = parts[1].strip() if len(parts) > 1 else ""
            if not code:
                await self._safe_send(
                    chat_id=chat_id,
                    text="Please provide your link code, e.g. `/link LINK-XXXXXXXX`.",
                )
                return TelegramWebhookResultDTO(status="link_failed")
            now = datetime.now(tz=UTC)
            async with self._uow:
                existing_tg_user = await self._uow.users.get_by_telegram_id(tg_user_id)
                linked_user_id = await self._uow.telegram.consume_link_code(code=code, now=now)
                if linked_user_id is None:
                    await self._uow.commit()
                    await self._safe_send(
                        chat_id=chat_id,
                        text=(
                            "Invalid or expired link code. Please generate a new code in Settings."
                        ),
                    )
                    return TelegramWebhookResultDTO(status="link_failed")

                if existing_tg_user is not None and existing_tg_user.id != linked_user_id:
                    await self._uow.rollback()
                    await self._safe_send(
                        chat_id=chat_id,
                        text="This Telegram account is already linked to another user.",
                    )
                    return TelegramWebhookResultDTO(status="link_failed")

                user = await self._uow.users.get_by_id(linked_user_id)
                if user is None:
                    await self._uow.commit()
                    await self._safe_send(
                        chat_id=chat_id,
                        text="The account for this link code no longer exists.",
                    )
                    return TelegramWebhookResultDTO(status="link_failed")

                user.link_telegram(tg_user_id)
                await self._uow.users.update(user)
                await self._uow.commit()

            await self._safe_send(
                chat_id=chat_id,
                text=(
                    "Your Telegram account is now linked! "
                    "Send any message to manage tasks or reminders."
                ),
            )
            return TelegramWebhookResultDTO(status="linked")

        if text == "/start":
            await self._safe_send(
                chat_id=chat_id,
                text=(
                    "Welcome to Personal AI Assistant! "
                    "Generate a link code in the web dashboard and send `/link <CODE>` to connect."
                ),
            )
            return TelegramWebhookResultDTO(status="onboarding_sent")

        async with self._uow:
            user = await self._uow.users.get_by_telegram_id(tg_user_id)

        if user is None:
            await self._safe_send(
                chat_id=chat_id,
                text=(
                    "Your Telegram account is not linked yet. "
                    "Generate a link code in the web dashboard and send `/link <CODE>`."
                ),
            )
            return TelegramWebhookResultDTO(status="unlinked_user")

        try:
            agent_result = await self._assistant_service.handle_message(
                user_id=user.id,
                channel=Channel.TELEGRAM,
                payload=ChatRequestInput(message=text),
            )
        except Exception as exc:
            logger.exception(
                "Telegram assistant execution failed",
                extra={"chat_id": chat_id, "exception_type": type(exc).__name__},
            )
            return TelegramWebhookResultDTO(status="error", detail=type(exc).__name__)
        await self._safe_send(chat_id=chat_id, text=agent_result.response)
        return TelegramWebhookResultDTO(status="processed", detail=str(agent_result.agent_run_id))

    async def sync_link_from_updates(self, user_id: uuid.UUID) -> UserDTO:
        """Refresh a webhook-linked profile or poll once for local development without a poller."""
        async with self._uow:
            refreshed = await self._uow.users.get_by_id(user_id)
            if refreshed is None:
                raise ResourceNotFoundError("User account not found.")
            if refreshed.telegram_id is not None:
                return UserDTO(
                    id=refreshed.id,
                    email=refreshed.email,
                    display_name=refreshed.display_name,
                    telegram_id=refreshed.telegram_id,
                    timezone=refreshed.timezone,
                    created_at=refreshed.created_at,
                )
            offset = await self._uow.telegram.get_next_update_offset(
                now=datetime.now(tz=UTC),
                max_attempts=MAX_UPDATE_ATTEMPTS,
            )
            await self._uow.commit()

        raw_updates = await self._telegram_client.fetch_updates(offset=offset)
        for raw in raw_updates:
            try:
                parsed = TelegramWebhookUpdate.model_validate(raw)
            except Exception:
                continue
            text = (parsed.message.text or "").strip() if parsed.message else ""
            if text.startswith("/link "):
                await self.handle_webhook_update(parsed)

        async with self._uow:
            refreshed = await self._uow.users.get_by_id(user_id)
            if refreshed is None:
                raise ResourceNotFoundError("User account not found.")
            if refreshed.telegram_id is None:
                raise ValidationError(
                    "Telegram has not delivered a matching link command yet. "
                    "Send `/link <CODE>` to the bot, then retry."
                )
            return UserDTO(
                id=refreshed.id,
                email=refreshed.email,
                display_name=refreshed.display_name,
                telegram_id=refreshed.telegram_id,
                timezone=refreshed.timezone,
                created_at=refreshed.created_at,
            )

    async def poll_updates_once(self) -> TelegramPollResultDTO:
        """Poll pending Telegram updates incrementally and route two-way messages."""
        async with self._uow:
            offset = await self._uow.telegram.get_next_update_offset(
                now=datetime.now(tz=UTC),
                max_attempts=MAX_UPDATE_ATTEMPTS,
            )
            await self._uow.commit()

        raw_updates = await self._telegram_client.fetch_updates(
            offset=offset,
        )
        processed = 0
        duplicates = 0
        ignored = 0

        for raw in raw_updates:
            try:
                parsed = TelegramWebhookUpdate.model_validate(raw)
            except Exception:
                ignored += 1
                continue
            outcome = await self.handle_webhook_update(parsed)
            if outcome.status == "duplicate_ignored":
                duplicates += 1
            elif outcome.status in {"ignored", "retry_later", "failed_final", "error"}:
                ignored += 1
            else:
                processed += 1

        return TelegramPollResultDTO(
            fetched=len(raw_updates),
            processed=processed,
            duplicates=duplicates,
            ignored=ignored,
        )
