"""FastAPI application factory and ASGI entrypoint."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import health_router
from app.api.v1 import api_v1_router
from app.core.config import Settings, get_settings, validate_startup_config
from app.core.exceptions import register_exception_handlers
from app.core.logging import RequestContextMiddleware, configure_logging
from app.infrastructure.ai.factory import create_ai_provider
from app.infrastructure.database.session import DatabaseManager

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

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        ai_provider = create_ai_provider(resolved_settings)
        db_manager = DatabaseManager(resolved_settings)
        app.state.settings = resolved_settings
        app.state.ai_provider = ai_provider
        app.state.db_manager = db_manager
        logger.info(
            "Application startup complete",
            extra={"config": resolved_settings.redacted_summary()},
        )
        try:
            yield
        finally:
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
    application.include_router(api_v1_router)

    return application


app = create_app()
