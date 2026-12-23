"""Authenticated Streamable HTTP MCP server with user isolation and rate limiting."""

from __future__ import annotations

import hmac
import json
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Callable
from typing import Any

from starlette.types import ASGIApp, Receive, Scope, Send

from app.application.interfaces.embedding_provider import EmbeddingProvider
from app.application.interfaces.repositories import UnitOfWork
from app.core.config import Settings
from app.core.security import decode_access_token
from app.domain.exceptions import DomainPermissionError
from app.mcp.tools.registry import (
    mcp_embedding_provider_ctx,
    mcp_uow_factory_ctx,
    mcp_user_id_ctx,
    mcp_user_timezone_ctx,
    register_mcp_tools,
)
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings


class _SlidingWindowRateLimiter:
    """In-memory per-user sliding-window rate limiter for MCP requests."""

    def __init__(self, *, max_requests: int = 60, window_seconds: float = 60.0) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self._window_seconds
        # Prune stale empty keys periodically to keep memory bounded
        if len(self._buckets) > 1024:
            stale_keys = [k for k, q in self._buckets.items() if not q or q[-1] < cutoff]
            for stale_key in stale_keys:
                del self._buckets[stale_key]

        bucket = self._buckets[key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= self._max_requests:
            return False
        bucket.append(now)
        return True


class MCPAuthMiddleware:
    """ASGI middleware enforcing MCP Bearer auth, user verification, and rate limits."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        settings: Settings,
        uow_factory: Callable[[], UnitOfWork],
        embedding_provider_factory: Callable[[], EmbeddingProvider | None] | None = None,
        rate_limit_requests: int = 60,
        rate_limit_window_seconds: float = 60.0,
    ) -> None:
        self._app = app
        self._settings = settings
        self._uow_factory = uow_factory
        self._embedding_provider_factory = embedding_provider_factory
        self._limiter = _SlidingWindowRateLimiter(
            max_requests=rate_limit_requests,
            window_seconds=rate_limit_window_seconds,
        )

    async def _send_json_error(self, send: Send, status_code: int, code: str, message: str) -> None:
        body = json.dumps({"error": {"code": code, "message": message}}).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": status_code,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

    async def _authenticate(self, headers: dict[bytes, bytes]) -> tuple[uuid.UUID, str] | None:
        auth_raw = headers.get(b"authorization", b"").decode("latin-1").strip()
        if not auth_raw.lower().startswith("bearer "):
            return None
        token = auth_raw[7:].strip()
        if not token:
            return None

        # Option 1: Static MCP_AUTH_TOKEN paired with verified X-User-ID header
        configured_mcp_token = (
            self._settings.mcp_auth_token.get_secret_value().strip()
            if self._settings.mcp_auth_token
            else ""
        )
        if configured_mcp_token and hmac.compare_digest(
            token.encode("utf-8"), configured_mcp_token.encode("utf-8")
        ):
            raw_user_id = headers.get(b"x-user-id", b"").decode("latin-1").strip()
            if not raw_user_id:
                return None
            try:
                candidate_id = uuid.UUID(raw_user_id)
            except ValueError:
                return None
            uow = self._uow_factory()
            async with uow:
                user = await uow.users.get_by_id(candidate_id)
                return (user.id, user.timezone) if user else None

        # Option 2: User JWT bearer token
        try:
            user_id = decode_access_token(
                token=token,
                secret_key=self._settings.secret_key.get_secret_value(),
                algorithm=self._settings.jwt_algorithm,
            )
        except DomainPermissionError:
            return None

        uow = self._uow_factory()
        async with uow:
            user = await uow.users.get_by_id(user_id)
            return (user.id, user.timezone) if user else None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        auth_result = await self._authenticate(headers)
        if auth_result is None:
            await self._send_json_error(
                send,
                401,
                "mcp_unauthorized",
                "Valid MCP authentication credentials and user identity are required.",
            )
            return
        user_id, user_timezone = auth_result

        if not self._limiter.allow(str(user_id)):
            await self._send_json_error(
                send,
                429,
                "mcp_rate_limited",
                "MCP rate limit exceeded. Please retry later.",
            )
            return

        embedding_provider = (
            self._embedding_provider_factory() if self._embedding_provider_factory else None
        )
        user_token = mcp_user_id_ctx.set(user_id)
        tz_token = mcp_user_timezone_ctx.set(user_timezone or "UTC")
        uow_token = mcp_uow_factory_ctx.set(self._uow_factory)
        emb_token = mcp_embedding_provider_ctx.set(embedding_provider)
        try:
            await self._app(scope, receive, send)
        finally:
            mcp_user_id_ctx.reset(user_token)
            mcp_user_timezone_ctx.reset(tz_token)
            mcp_uow_factory_ctx.reset(uow_token)
            mcp_embedding_provider_ctx.reset(emb_token)


def create_mcp_server() -> FastMCP:
    """Instantiate and register tools on the FastMCP Streamable HTTP server."""
    mcp = FastMCP(
        name="personal-ai-assistant-mcp",
        instructions="Authenticated Personal AI Assistant MCP Server.",
        streamable_http_path="/",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    register_mcp_tools(mcp)
    return mcp


def build_authenticated_mcp_asgi(
    *,
    mcp: FastMCP,
    settings: Settings,
    uow_factory: Callable[[], UnitOfWork],
    embedding_provider_factory: Callable[[], EmbeddingProvider | None] | None = None,
    rate_limit_requests: int = 60,
) -> tuple[ASGIApp, Any]:
    """Build the authenticated ASGI app and return (asgi_app, streamable_http_starlette)."""
    starlette_app = mcp.streamable_http_app()
    wrapped = MCPAuthMiddleware(
        starlette_app,
        settings=settings,
        uow_factory=uow_factory,
        embedding_provider_factory=embedding_provider_factory,
        rate_limit_requests=rate_limit_requests,
    )
    return wrapped, starlette_app
