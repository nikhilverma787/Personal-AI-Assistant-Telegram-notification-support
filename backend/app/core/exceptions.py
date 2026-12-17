"""Centralised application exception hierarchy and FastAPI error handlers."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import get_request_id
from app.domain.exceptions import DomainError

logger = logging.getLogger("app.exceptions")


class ApplicationError(Exception):
    """Base exception for all controlled domain and application errors."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_code: str = "application_error"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code
        if status_code is not None:
            self.status_code = status_code
        self.details = details or {}


class ValidationError(ApplicationError):
    """Raised when input or domain validation fails."""

    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_code = "validation_error"


class ResourceNotFoundError(ApplicationError):
    """Raised when a requested resource does not exist or is not accessible."""

    status_code = status.HTTP_404_NOT_FOUND
    default_code = "resource_not_found"


class PermissionDeniedError(ApplicationError):
    """Raised when an authenticated actor lacks permission for an action."""

    status_code = status.HTTP_403_FORBIDDEN
    default_code = "permission_denied"


class ConflictError(ApplicationError):
    """Raised when an operation conflicts with current resource state."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "conflict_error"


class ProviderError(ApplicationError):
    """Raised when an external AI provider fails."""

    status_code = status.HTTP_502_BAD_GATEWAY
    default_code = "provider_error"


class ProviderTimeoutError(ProviderError):
    """Raised when an AI provider call exceeds its configured timeout."""

    status_code = status.HTTP_504_GATEWAY_TIMEOUT
    default_code = "provider_timeout"


class ProviderRateLimitError(ProviderError):
    """Raised when an AI provider rejects a request due to rate limiting."""

    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    default_code = "provider_rate_limit"


class DatabaseError(ApplicationError):
    """Raised when a persistence operation fails unexpectedly."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_code = "database_error"


class IntegrationError(ApplicationError):
    """Raised when a third-party integration fails."""

    status_code = status.HTTP_502_BAD_GATEWAY
    default_code = "integration_error"


class TelegramDeliveryError(IntegrationError):
    """Raised when delivering a message or notification via Telegram fails."""

    status_code = status.HTTP_502_BAD_GATEWAY
    default_code = "telegram_delivery_error"


def _error_payload(
    *,
    code: str,
    message: str,
    details: dict[str, Any] | list[Any] | None = None,
) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "request_id": get_request_id(),
            "details": details if details is not None else {},
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Attach centralised exception handlers to the FastAPI application."""

    @app.exception_handler(ApplicationError)
    async def handle_application_error(request: Request, exc: ApplicationError) -> JSONResponse:
        logger.warning(
            "Application error handled",
            extra={
                "error_code": exc.code,
                "status_code": exc.status_code,
                "path": request.url.path,
            },
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(
                code=exc.code,
                message=exc.message,
                details=exc.details,
            ),
        )

    @app.exception_handler(DomainError)
    async def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
        logger.warning(
            "Domain error handled",
            extra={
                "error_code": exc.code,
                "status_code": exc.status_code,
                "path": request.url.path,
            },
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(
                code=exc.code,
                message=exc.message,
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        sanitized_errors = [
            {
                "loc": list(err.get("loc", ())),
                "msg": str(err.get("msg", "Invalid input")),
                "type": str(err.get("type", "value_error")),
            }
            for err in exc.errors()
        ]
        logger.info(
            "Request validation failed",
            extra={"path": request.url.path, "error_count": len(sanitized_errors)},
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_payload(
                code="request_validation_error",
                message="Request validation failed.",
                details={"errors": sanitized_errors},
            ),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(
                code=f"http_{exc.status_code}",
                message=str(exc.detail),
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "Unhandled server exception",
            extra={"path": request.url.path, "exception_type": type(exc).__name__},
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload(
                code="internal_server_error",
                message="An unexpected internal error occurred.",
            ),
        )
