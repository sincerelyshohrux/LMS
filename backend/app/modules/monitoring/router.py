from typing import Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field, field_validator

from app.core.config import get_settings
from app.core.context import get_request_context
from app.core.http_security import ip_rate_limit, require_trusted_origin
from app.core.permissions import Principal, require_permission
from app.modules.monitoring import service

monitoring_router = APIRouter(tags=["monitoring"])


class ClientError(BaseModel):
    """What a browser may report about a crash: no form data, no tokens, no query strings."""

    kind: str = Field(max_length=120)
    message: str = Field(max_length=500)
    stack: str | None = Field(None, max_length=4000)
    path: str = Field(max_length=300)
    release: str | None = Field(None, max_length=40)

    @field_validator("path")
    @classmethod
    def _path_only(cls, v: str) -> str:
        return v.split("?", 1)[0].split("#", 1)[0]


class ErrorEntry(BaseModel):
    at: str
    source: str
    kind: str
    message: str
    request_id: str | None = None
    path: str | None = None
    method: str | None = None
    stack: str | None = None
    release: str | None = None
    user_agent: str | None = None


@monitoring_router.post(
    "/client-errors",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[
        Depends(require_trusted_origin),
        Depends(
            ip_rate_limit("client-errors", lambda: get_settings().public_rate_per_ip_per_minute)
        ),
    ],
)
async def report_client_error(data: ClientError) -> None:
    """Public on purpose (a crash can happen before login); same-origin and rate-limited."""
    service.logger.warning(
        "client error",
        extra={"client_kind": data.kind, "client_path": data.path, "client_message": data.message},
    )
    await service.record(
        "client",
        data.kind,
        data.message,
        path=data.path,
        stack=data.stack,
        release=data.release,
        user_agent=(get_request_context().user_agent or "")[:200] or None,
    )


@monitoring_router.get("/system/errors", response_model=list[ErrorEntry])
async def recent_errors(
    limit: int = Query(100, ge=1, le=300),
    _: Principal = Depends(require_permission("audit.view")),
) -> list[dict[str, Any]]:
    """The latest server and browser errors, newest first."""
    return await service.recent(limit)
