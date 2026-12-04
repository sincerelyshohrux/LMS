"""HTTP-level protections: security headers and an Origin check for cookie-based endpoints."""

import json
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from fastapi import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings
from app.core.context import get_request_context
from app.core.errors import Forbidden, TooManyRequests, error_body
from app.core.redis import hit_rate_limit

_DOCS_PATHS = ("/docs", "/openapi.json")


class SecurityHeadersMiddleware:
    """Adds conservative security headers to every API response."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        is_docs = scope["path"].startswith(_DOCS_PATHS)
        production = get_settings().env == "production"

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = message.setdefault("headers", [])
                headers.extend(
                    [
                        (b"x-content-type-options", b"nosniff"),
                        (b"x-frame-options", b"DENY"),
                        (b"referrer-policy", b"no-referrer"),
                        (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                        (b"cross-origin-opener-policy", b"same-origin"),
                    ]
                )
                if not is_docs:
                    # JSON API: nothing may be loaded or framed from these responses.
                    headers.append(
                        (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'")
                    )
                    headers.append((b"cache-control", b"no-store"))
                if production:
                    headers.append(
                        (b"strict-transport-security", b"max-age=63072000; includeSubDomains")
                    )
            await send(message)

        await self.app(scope, receive, send_wrapper)


def require_trusted_origin(request: Request) -> None:
    """CSRF defence for endpoints authenticated by the refresh cookie.

    SameSite=Strict already blocks cross-site requests in modern browsers; this also rejects
    any request whose Origin is neither the API's own origin nor an allowed frontend origin.
    """
    origin = request.headers.get("origin")
    if origin is None:
        return  # non-browser clients (curl, mobile) do not send Origin
    allowed = {o.rstrip("/") for o in get_settings().cors_origins}
    if origin.rstrip("/") in allowed:
        return
    if urlsplit(origin).netloc == request.headers.get("host"):
        return
    raise Forbidden("ORIGIN_NOT_ALLOWED", "Request origin is not allowed")


class BodySizeLimitMiddleware:
    """Rejects request bodies over MAX_REQUEST_BODY_BYTES with 413, before a handler reads them.

    Checks the declared Content-Length and also counts streamed bytes (chunked uploads).
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = get_settings().max_request_body_bytes
        declared = dict(scope.get("headers") or []).get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > limit:
            await _too_large(send, limit)
            return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _BodyTooLarge
            return message

        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        # A streamed body that grows past the limit stops being read: FastAPI answers 400
        # (unreadable body) or, if the error reaches us first, we answer 413.
        try:
            await self.app(scope, limited_receive, tracking_send)
        except _BodyTooLarge:
            if not started:
                await _too_large(send, limit)


class _BodyTooLarge(Exception):
    pass


async def _too_large(send: Send, limit: int) -> None:
    body = json.dumps(
        error_body("PAYLOAD_TOO_LARGE", "Request body is too large", {"max_bytes": limit})
    ).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


def ip_rate_limit(name: str, per_minute: Callable[[], int]) -> Callable[[], Awaitable[None]]:
    """Dependency: at most `per_minute()` requests per client IP and minute for this endpoint."""

    async def check() -> None:
        ip = get_request_context().ip or "unknown"
        if await hit_rate_limit(f"rl:{name}:ip:{ip}", per_minute()):
            raise TooManyRequests("RATE_LIMITED", "Too many requests, try again in a minute")

    return check
