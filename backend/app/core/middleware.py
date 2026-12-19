"""Request middleware: request IDs, access logs, security headers, rate limiting,
CSRF enforcement.

Order (outermost first at runtime): CORS → RequestContext → SecurityHeaders →
CSRF → RateLimit → routes. ``add_middleware`` makes the *last* added middleware
outermost, which is why they are added in reverse below.
"""

import hashlib
import logging
import secrets
import time
import uuid

from fastapi import Request
from sqlalchemy import select
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

from app.core.security import hash_token
from app.models.user import UserSession

logger = logging.getLogger("cybercircle.request")

_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_CSRF_EXEMPT_SUFFIXES = ("/auth/login", "/auth/register")


def _error_response(
    status_code: int, code: str, message: str, request_id: str | None
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": [],
                "request_id": request_id,
            }
        },
    )


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        request.state.request_id = request_id
        started = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": duration_ms,
                "user_id": getattr(request.state, "user_id", None),
            },
        )
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        if request.app.state.settings.session_cookie_secure:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


def _route_class(path: str) -> str | None:
    if path.endswith("/auth/login") or path.endswith("/auth/register"):
        return "auth"
    if "/scans" in path or "/compare" in path:
        return "scan"
    if "/community" in path:
        return "community"
    if "/academy/quiz" in path:
        return "quiz"
    return None


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        settings = request.app.state.settings
        if not settings.rate_limit_enabled or request.method not in _UNSAFE_METHODS:
            return await call_next(request)

        route_class = _route_class(request.url.path)
        if route_class is None:
            return await call_next(request)

        limits = {
            "auth": settings.rate_limit_auth_per_minute,
            "scan": settings.rate_limit_scan_per_minute,
            "community": settings.rate_limit_community_per_minute,
            "quiz": settings.rate_limit_quiz_per_minute,
        }
        limit = limits[route_class]
        client = request.client.host if request.client else "unknown"
        client_key = hashlib.sha256(client.encode("utf-8")).hexdigest()[:16]
        allowed, retry_after = request.app.state.limiter.hit(
            f"{route_class}:{client_key}", limit
        )
        if not allowed:
            response = _error_response(
                429,
                "rate_limited",
                "Too many requests. Please slow down and try again shortly.",
                getattr(request.state, "request_id", None),
            )
            response.headers["Retry-After"] = str(int(retry_after) + 1)
            return response
        return await call_next(request)


class CSRFMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        if request.method not in _UNSAFE_METHODS:
            return await call_next(request)
        path = request.url.path
        if any(path.endswith(suffix) for suffix in _CSRF_EXEMPT_SUFFIXES):
            return await call_next(request)

        settings = request.app.state.settings
        cookie_token = request.cookies.get(settings.session_cookie_name)
        if not cookie_token:
            # No session yet: the endpoint itself returns 401.
            return await call_next(request)

        expected_csrf: str | None = None
        db = request.app.state.db
        with db.session() as session:
            row = session.scalar(
                select(UserSession).where(UserSession.token_hash == hash_token(cookie_token))
            )
            if row is not None:
                expected_csrf = row.csrf_token
        if expected_csrf is None:
            return await call_next(request)

        provided = request.headers.get("x-csrf-token", "")
        if not secrets.compare_digest(provided, expected_csrf):
            return _error_response(
                403,
                "csrf.invalid",
                "Missing or invalid CSRF token.",
                getattr(request.state, "request_id", None),
            )
        return await call_next(request)
