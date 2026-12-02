"""Per-request context (request id, client ip, user agent) stored in contextvars.

Set by RequestContextMiddleware; read by logging and the audit helper so services do not
need the Request object.
"""

from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class RequestContext:
    request_id: str | None = None
    ip: str | None = None
    user_agent: str | None = None


_ctx: ContextVar[RequestContext] = ContextVar(
    "request_context",
    default=RequestContext(),  # noqa: B039 - frozen dataclass, immutable
)


def get_request_context() -> RequestContext:
    return _ctx.get()


def set_request_context(ctx: RequestContext) -> None:
    _ctx.set(ctx)
