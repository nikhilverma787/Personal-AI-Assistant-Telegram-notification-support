"""Pure Python domain exceptions with no framework or infrastructure dependencies."""

from __future__ import annotations


class DomainError(Exception):
    """Base exception for domain invariant and business rule violations."""

    code: str = "domain_error"
    status_code: int = 400

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code


class DomainValidationError(DomainError):
    """Raised when domain entity data violates invariants."""

    code = "validation_error"
    status_code = 422


class DomainConflictError(DomainError):
    """Raised when an entity state transition is invalid."""

    code = "conflict_error"
    status_code = 409


class DomainNotFoundError(DomainError):
    """Raised when a domain aggregate cannot be found."""

    code = "resource_not_found"
    status_code = 404


class DomainPermissionError(DomainError):
    """Raised when a domain ownership or consent rule is violated."""

    code = "permission_denied"
    status_code = 403
