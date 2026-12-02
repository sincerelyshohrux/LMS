import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.pagination import Page, PageParams, page_params
from app.core.permissions import Principal, require_permission
from app.modules.audit import service
from app.modules.audit.schemas import AuditLogOut, LoginHistoryOut

router = APIRouter(tags=["audit"])


@router.get("/audit-logs", response_model=Page[AuditLogOut])
async def list_audit_logs(
    actor_id: uuid.UUID | None = None,
    action: str | None = Query(None, max_length=64),
    entity_type: str | None = Query(None, max_length=64),
    entity_id: str | None = Query(None, max_length=64),
    branch_id: uuid.UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    params: PageParams = Depends(page_params),
    principal: Principal = Depends(require_permission("audit.view")),
    session: AsyncSession = Depends(get_session),
) -> Page[AuditLogOut]:
    filters = service.AuditFilters(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        branch_id=branch_id,
        date_from=date_from,
        date_to=date_to,
    )
    items, total = await service.list_audit_logs(session, principal, filters, params)
    return Page(items=[AuditLogOut.model_validate(i) for i in items], total=total)


@router.get("/login-history", response_model=Page[LoginHistoryOut])
async def list_login_history(
    user_id: uuid.UUID | None = None,
    success: bool | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    params: PageParams = Depends(page_params),
    principal: Principal = Depends(require_permission("audit.view")),
    session: AsyncSession = Depends(get_session),
) -> Page[LoginHistoryOut]:
    items, total = await service.list_login_history(
        session, principal, params, user_id, success, date_from, date_to
    )
    return Page(items=[LoginHistoryOut.model_validate(i) for i in items], total=total)
