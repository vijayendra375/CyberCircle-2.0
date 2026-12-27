"""Request middleware: request IDs, access logs, security headers, rate limiting,
CSRF enforcement.

Order (outermost first at runtime): CORS → RequestContext → SecurityHeaders →
CSRF → RateLimit → routes. ``add_middleware`` makes the *last* added middleware
outermost, which is why they are added in reverse below.
"""

import hashlib
import json
import logging
import re
import secrets
import time
import uuid

from fastapi import Request
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

from app.core.ratelimit import persistent_hit
from app.core.security import client_ip_from_request, hash_token
from app.core.time import utcnow
from app.models.user import UserSession

logger = logging.getLogger("cybercircle.request")


def _persistent_rate_limit(database, key: str, limit: int) -> tuple[bool, float]:
    with database.session() as session:
        return persistent_hit(session, key, limit)

_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_CSRF_EXEMPT_SUFFIXES = (
    "/auth/login",
    "/auth/register",
    "/auth/verify-email",
    "/auth/resend-verification",
    "/auth/password-reset/request",
    "/auth/password-reset/complete",
    "/scans/demo/message",
    "/scans/demo/url",
)

# Client-supplied request ids are untrusted: only echo one that is a safe
# correlation token; anything else gets a generated id (log-injection guard).
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,64}$")



class RequestSizeLimitMiddleware:
    """Bound request-body memory use, including requests without Content-Length."""

    def __init__(self, app, max_body_bytes: int) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def _reject(self, scope, send, status_code: int, code: str, message: str) -> None:
        request_id = (scope.get("state") or {}).get("request_id")
        body = json.dumps(
            {
                "error": {
                    "code": code,
                    "message": message,
                    "details": [],
                    "request_id": request_id,
                }
            }
        ).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": status_code,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                    (b"cache-control", b"no-store"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        length_headers = [
            value for name, value in scope.get("headers", []) if name.lower() == b"content-length"
        ]
        # RFC framing ambiguity: reject duplicates even when byte-identical.
        if len(length_headers) > 1:
            await self._reject(
                scope, send, 400, "request.invalid_length", "Invalid Content-Length header."
            )
            return
        if length_headers:
            raw_length = length_headers[0]
            # Accept only a non-empty sequence of ASCII decimal digits. int()
            # alone also accepts signs and surrounding whitespace.
            if not raw_length or any(byte < 48 or byte > 57 for byte in raw_length):
                await self._reject(
                    scope, send, 400, "request.invalid_length", "Invalid Content-Length header."
                )
                return
            declared_length = int(raw_length)
            if declared_length > self.max_body_bytes:
                await self._reject(
                    scope, send, 413, "request.too_large", "Request body exceeds the allowed size."
                )
                return

        buffered = []
        total_bytes = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                buffered.append(message)
                continue
            total_bytes += len(message.get("body", b""))
            if total_bytes > self.max_body_bytes:
                await self._reject(
                    scope, send, 413, "request.too_large", "Request body exceeds the allowed size."
                )
                return
            buffered.append(message)
            if not message.get("more_body", False):
                break

        index = 0

        async def replay_receive():
            nonlocal index
            if index < len(buffered):
                message = buffered[index]
                index += 1
                return message
            return await receive()

        await self.app(scope, replay_receive, send)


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
        supplied_id = request.headers.get("x-request-id") or ""
        request_id = supplied_id if _REQUEST_ID_PATTERN.match(supplied_id) else uuid.uuid4().hex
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
    if path.endswith(
        ("/auth/login", "/auth/register", "/auth/verify-email", "/auth/resend-verification", "/auth/password-reset/request", "/auth/password-reset/complete")
    ):
        return "auth"
    if "/scans" in path or "/compare" in path:
        return "scan"
    if "/community" in path or "/threats" in path:
        return "community"
    if "/safety-assistant" in path:
        return "privacy"
    if "/academy" in path:
        return "quiz"
    if "/privacy" in path:
        return "privacy"
    return None


def client_identifier(
    headers, remote_host: str | None, trusted_proxy_cidrs: str = ""
) -> str:
    """Resolve the client identity using only explicitly trusted proxy hops."""
    return client_ip_from_request(headers, remote_host, trusted_proxy_cidrs)

def _authenticated_user_id(database, cookie_token: str) -> int | None:
    """Resolve a live session to its user for per-account scan throttling."""
    with database.session() as session:
        return session.scalar(
            select(UserSession.user_id).where(
                UserSession.token_hash == hash_token(cookie_token),
                UserSession.expires_at > utcnow(),
            )
        )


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
            "privacy": settings.rate_limit_privacy_per_minute,
        }
        limit = limits[route_class]
        client = client_identifier(
            request.headers,
            request.client.host if request.client else None,
            settings.trusted_proxy_cidrs,
        )
        client_key = hashlib.sha256(client.encode("utf-8")).hexdigest()[:16]
        limiter_keys: list[tuple[str, int]] = [(f"{route_class}:{client_key}", limit)]

        if route_class == "scan":
            is_public_demo = "/scans/demo/" in request.url.path
            if is_public_demo:
                # Public demo traffic stays IP-scoped, but allow a shared
                # school NAT to serve a 150-200 student burst. This remains
                # a hard aggregate ceiling, not an unlimited public endpoint.
                demo_limit = max(limit * 10, 200)
                limiter_keys = [(f"scan:demo:{client_key}", demo_limit)]
            else:
                cookie_token = request.cookies.get(settings.session_cookie_name)
                user_id = None
                if cookie_token:
                    user_id = await run_in_threadpool(
                        _authenticated_user_id, request.app.state.db, cookie_token
                    )
                if user_id is not None:
                    # A school/shared NAT must not make one student's scans
                    # consume another student's personal allowance. Keep a
                    # separate generous aggregate ceiling for abuse control.
                    limiter_keys = [
                        (f"scan:user:{user_id}", limit),
                        (f"scan:ip-ceiling:{client_key}", limit * 40),
                    ]

        try:
            for limiter_key, limiter_limit in limiter_keys:
                if settings.is_production:
                    # Vercel functions do not share process memory. Production
                    # counters therefore use one atomic database upsert.
                    allowed, retry_after = await run_in_threadpool(
                        _persistent_rate_limit, request.app.state.db, limiter_key, limiter_limit
                    )
                else:
                    allowed, retry_after = request.app.state.limiter.hit(
                        limiter_key, limiter_limit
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
        except Exception:
            logger.exception("persistent_rate_limit_unavailable")
            return _error_response(
                503,
                "security_control_unavailable",
                "A required security control is temporarily unavailable. Please retry.",
                getattr(request.state, "request_id", None),
            )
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
