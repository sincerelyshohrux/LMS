"""HTTP-level protections: security headers and an Origin check for cookie-based endpoints."""

from urllib.parse import urlsplit

from fastapi import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings
from app.core.errors import Forbidden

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
