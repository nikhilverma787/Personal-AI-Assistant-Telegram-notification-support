"""Security utilities, correlation ID generation, and secret redaction helpers."""

from __future__ import annotations

import re
import uuid
from collections.abc import Mapping, Sequence
from typing import Any

REDACTED_VALUE = "***REDACTED***"

SENSITIVE_KEY_FRAGMENTS: tuple[str, ...] = (
    "secret",
    "password",
    "passwd",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "service_role_key",
    "private_key",
)

_DSN_PASSWORD_RE = re.compile(r"(://[^:/\s]+:)([^@/\s]+)(@)")
_BEARER_RE = re.compile(r"(?i)\b(Bearer\s+)([A-Za-z0-9\-._~+/]+=*)")


def generate_request_id() -> str:
    """Return a globally unique correlation ID for a request."""
    return str(uuid.uuid4())


def is_sensitive_key(key: str) -> bool:
    """Return True if a mapping key likely holds a secret or credential."""
    lowered = key.lower()
    return any(fragment in lowered for fragment in SENSITIVE_KEY_FRAGMENTS)


def redact_secrets(text: str, extra_secrets: Sequence[str] = ()) -> str:
    """Mask known secrets, bearer tokens, and database credentials in text."""
    redacted = _DSN_PASSWORD_RE.sub(rf"\1{REDACTED_VALUE}\3", text)
    redacted = _BEARER_RE.sub(rf"\1{REDACTED_VALUE}", redacted)
    for secret in extra_secrets:
        if secret and len(secret) >= 4:
            redacted = redacted.replace(secret, REDACTED_VALUE)
    return redacted


def redact_mapping(
    data: Mapping[str, Any],
    extra_secrets: Sequence[str] = (),
) -> dict[str, Any]:
    """Recursively redact sensitive keys and credential patterns in a mapping."""
    sanitized: dict[str, Any] = {}
    for key, value in data.items():
        if is_sensitive_key(key):
            sanitized[key] = REDACTED_VALUE if value not in (None, "") else ""
        elif isinstance(value, Mapping):
            sanitized[key] = redact_mapping(value, extra_secrets=extra_secrets)
        elif isinstance(value, list):
            sanitized[key] = [
                redact_mapping(item, extra_secrets=extra_secrets)
                if isinstance(item, Mapping)
                else (
                    redact_secrets(item, extra_secrets=extra_secrets)
                    if isinstance(item, str)
                    else item
                )
                for item in value
            ]
        elif isinstance(value, str):
            sanitized[key] = redact_secrets(value, extra_secrets=extra_secrets)
        else:
            sanitized[key] = value
    return sanitized
