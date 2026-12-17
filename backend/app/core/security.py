"""Security utilities, password hashing, JWT tokens, correlation IDs, and secret redaction."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt

from app.domain.exceptions import DomainPermissionError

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
_PBKDF2_ITERATIONS = 310_000


def generate_request_id() -> str:
    """Return a globally unique correlation ID for a request."""
    return str(uuid.uuid4())


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with a random salt."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        _PBKDF2_ITERATIONS,
    ).hex()
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a PBKDF2-HMAC-SHA256 hash."""
    try:
        scheme, iter_str, salt, expected_digest = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
    except ValueError:
        return False

    computed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
    ).hex()
    return hmac.compare_digest(computed, expected_digest)


def create_access_token(
    *,
    subject: str,
    secret_key: str,
    algorithm: str = "HS256",
    expires_minutes: int = 1440,
) -> str:
    """Mint a signed JWT access token for an authenticated user ID."""
    now = datetime.now(tz=UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "iat": now,
        "exp": now + timedelta(minutes=expires_minutes),
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, secret_key, algorithm=algorithm)


def decode_access_token(
    *,
    token: str,
    secret_key: str,
    algorithm: str = "HS256",
) -> uuid.UUID:
    """Validate a JWT access token and return the authenticated user UUID."""
    try:
        payload = jwt.decode(token, secret_key, algorithms=[algorithm])
        subject = payload.get("sub")
        if not isinstance(subject, str):
            raise DomainPermissionError("Invalid authentication token subject.")
        return uuid.UUID(subject)
    except DomainPermissionError:
        raise
    except (jwt.PyJWTError, ValueError) as exc:
        raise DomainPermissionError("Invalid or expired authentication token.") from exc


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
