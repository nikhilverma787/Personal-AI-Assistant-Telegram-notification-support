"""FastAPI application factory and ASGI entrypoint."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import health_router
from app.api.internal import internal_router
from app.api.v1 import api_v1_router
from app.core.config import Settings, get_settings, validate_startup_config
from app.core.exceptions import register_exception_handlers
from app.core.logging import RequestContextMiddleware, configure_logging
from app.infrastructure.ai.embeddings import create_embedding_provider
from app.infrastructure.ai.factory import create_ai_provider
from app.infrastructure.database.session import DatabaseManager
from app.infrastructure.repositories.unit_of_work import SqlAlchemyUnitOfWork
from app.infrastructure.telegram.client import (
    NoopTelegramClient,
    TelegramBotClient,
    TelegramClient,
)
from app.mcp.server import build_authenticated_mcp_asgi, create_mcp_server
from app.workers.reminder_dispatch import run_embedded_reminder_scheduler
from app.workers.telegram_webhook import run_telegram_tunnel_sync_loop

logger = logging.getLogger("app.main")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()
    validate_startup_config(resolved_settings)
    configure_logging(
        log_level=resolved_settings.log_level,
        app_env=resolved_settings.app_env,
        extra_secrets=resolved_settings.secret_values_for_redaction(),
    )

    mcp_server = create_mcp_server() if resolved_settings.mcp_enabled else None

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            ai_provider = create_ai_provider(resolved_settings)
            embedding_provider = create_embedding_provider(resolved_settings)
            db_manager = DatabaseManager(resolved_settings)
            bot_token = (
                resolved_settings.telegram_bot_token.get_secret_value().strip()
                if resolved_settings.telegram_bot_token
                else ""
            )
            telegram_client: TelegramClient = (
                TelegramBotClient(bot_token=bot_token) if bot_token else NoopTelegramClient()
            )
            app.state.settings = resolved_settings
            app.state.ai_provider = ai_provider
            app.state.embedding_provider = embedding_provider
            app.state.db_manager = db_manager
            app.state.telegram_client = telegram_client
            if mcp_server is not None:
                await stack.enter_async_context(mcp_server.session_manager.run())
            tunnel_sync_task: asyncio.Task[None] | None = None
            tunnel_metrics_url = resolved_settings.telegram_tunnel_metrics_url.strip()
            webhook_secret = (
                resolved_settings.telegram_webhook_secret.get_secret_value().strip()
                if resolved_settings.telegram_webhook_secret
                else ""
            )
            if tunnel_metrics_url:
                if bot_token and webhook_secret:
                    tunnel_sync_task = asyncio.create_task(
                        run_telegram_tunnel_sync_loop(
                            metrics_url=tunnel_metrics_url,
                            bot_token=bot_token,
                            webhook_secret=webhook_secret,
                        )
                    )
                else:
                    logger.info(
                        "Telegram tunnel webhook auto-sync skipped because "
                        "TELEGRAM_BOT_TOKEN or TELEGRAM_WEBHOOK_SECRET is not set"
                    )
            reminder_scheduler_task: asyncio.Task[None] | None = None
            if resolved_settings.embedded_reminder_scheduler:
                reminder_scheduler_task = asyncio.create_task(
                    run_embedded_reminder_scheduler(
                        db_manager=db_manager,
                        telegram_client=telegram_client,
                        batch_size=resolved_settings.reminder_batch_size,
                    )
                )
            logger.info(
                "Application startup complete",
                extra={"config": resolved_settings.redacted_summary()},
            )
            try:
                yield
            finally:
                for bg_task in (tunnel_sync_task, reminder_scheduler_task):
                    if bg_task is not None:
                        bg_task.cancel()
                        with suppress(asyncio.CancelledError):
                            await bg_task
                await db_manager.dispose()
                logger.info("Application shutdown complete")

    application = FastAPI(
        title="Personal AI Assistant API",
        version="0.1.0",
        docs_url="/docs" if resolved_settings.app_env != "production" else None,
        redoc_url="/redoc" if resolved_settings.app_env != "production" else None,
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings

    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.add_middleware(RequestContextMiddleware)

    register_exception_handlers(application)
    application.include_router(health_router)
    application.include_router(internal_router)
    application.include_router(api_v1_router)

    if mcp_server is not None:
        mcp_asgi, _ = build_authenticated_mcp_asgi(
            mcp=mcp_server,
            settings=resolved_settings,
            uow_factory=lambda: SqlAlchemyUnitOfWork(application.state.db_manager.session_factory),
            embedding_provider_factory=lambda: getattr(
                application.state, "embedding_provider", None
            ),
        )
        application.mount("/mcp", mcp_asgi)

    return application


app = create_app()
