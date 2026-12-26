"""Domain error types mapped to the consistent API error envelope."""

from typing import Any


class AppError(Exception):
    status_code: int = 500
    code: str = "internal.error"

    def __init__(self, message: str, details: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or []


class ValidationFailed(AppError):
    status_code = 422
    code = "validation.failed"


class AuthError(AppError):
    status_code = 401
    code = "auth.required"


class ForbiddenError(AppError):
    status_code = 403
    code = "authz.denied"


class CSRFError(AppError):
    status_code = 403
    code = "csrf.invalid"


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"


class RateLimitedError(AppError):
    status_code = 429
    code = "rate_limited"

    def __init__(self, message: str, retry_after_seconds: float) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class UpstreamUnavailableError(AppError):
    status_code = 503
    code = "upstream.unavailable"
