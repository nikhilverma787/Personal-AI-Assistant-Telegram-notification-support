"""Structured JSON logging and HTTP request correlation middleware."""

from __future__ import annotations

import contextvars
import json
import logging
import sys
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.security import generate_request_id, redact_mapping, redact_secrets

REQUEST_ID_HEADER = "X-Request-ID"
_request_id_ctx: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "request_id", default=None
)

_RESERVED_LOG_RECORD_FIELDS = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "module",
        "msecs",
        "message",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "thread",
        "threadName",
        "taskName",
    }
)


def get_request_id() -> str | None:
    """Return the current request correlation ID, if bound."""
    return _request_id_ctx.get()


class JsonLogFormatter(logging.Formatter):
    """Formats log records as single-line JSON with secret redaction."""

    def __init__(self, app_env: str, extra_secrets: Sequence[str] = ()) -> None:
        super().__init__()
        self._app_env = app_env
        self._extra_secrets = tuple(extra_secrets)

    def format(self, record: logging.LogRecord) -> str:
        """Render a log record as redacted JSON."""
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_secrets(record.getMessage(), self._extra_secrets),
            "app_env": self._app_env,
        }
        request_id = get_request_id()
        if request_id:
            payload["request_id"] = request_id

        extras = {
            key: value
            for key, value in record.__dict__.items()
            if key not in _RESERVED_LOG_RECORD_FIELDS and not key.startswith("_")
        }
        if extras:
            payload["context"] = redact_mapping(extras, extra_secrets=self._extra_secrets)

        if record.exc_info:
            payload["exception"] = redact_secrets(
                self.formatException(record.exc_info), self._extra_secrets
            )

        return json.dumps(payload, default=str)


def _is_noisy_health_access_log(record: logging.LogRecord) -> bool:
    """Filter out repetitive successful /health probe lines from uvicorn.access."""
    msg = record.getMessage()
    return ('"GET /health/' in msg or '"GET / HTTP/' in msg) and " 200" in msg


class _DropHealthProbeFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return not _is_noisy_health_access_log(record)


def configure_logging(
    *,
    log_level: str = "INFO",
    app_env: str = "development",
    extra_secrets: Sequence[str] = (),
) -> None:
    """Configure root and uvicorn loggers to emit structured JSON to stdout."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLogFormatter(app_env=app_env, extra_secrets=extra_secrets))

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(log_level.upper())

    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uv_logger = logging.getLogger(logger_name)
        uv_logger.handlers.clear()
        uv_logger.propagate = True
        if logger_name == "uvicorn.access":
            uv_logger.filters.clear()
            uv_logger.addFilter(_DropHealthProbeFilter())

    # Silence verbose per-request INFO chatter from httpx/httpcore internal polling
    for quiet_logger in ("httpx", "httpcore"):
        logging.getLogger(quiet_logger).setLevel(logging.WARNING)


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Binds a correlation ID to each request and emits structured access logs."""

    def __init__(self, app: Any) -> None:
        super().__init__(app)
        self._logger = logging.getLogger("app.http")

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming_id = request.headers.get(REQUEST_ID_HEADER, "").strip()
        request_id = incoming_id[:64] if incoming_id else generate_request_id()
        token = _request_id_ctx.set(request_id)
        start = time.perf_counter()

        try:
            try:
                response = await call_next(request)
            except Exception:
                duration_ms = round((time.perf_counter() - start) * 1000, 2)
                self._logger.exception(
                    "HTTP request failed",
                    extra={
                        "method": request.method,
                        "path": request.url.path,
                        "duration_ms": duration_ms,
                    },
                )
                raise

            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            response.headers[REQUEST_ID_HEADER] = request_id
            if not (request.url.path.startswith("/health/") and response.status_code < 400):
                self._logger.info(
                    "HTTP request completed",
                    extra={
                        "method": request.method,
                        "path": request.url.path,
                        "status_code": response.status_code,
                        "duration_ms": duration_ms,
                    },
                )
            return response
        finally:
            _request_id_ctx.reset(token)
