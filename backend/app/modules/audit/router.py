import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.pagination import Page, PageParams, page_params
from app.core.permissions import Principal, require_permission
from app.modules.audit import dashboard, service
from app.modules.audit.schemas import (
    AuditLogOut,
    DashboardOverview,
    DashboardTrends,
    LoginHistoryOut,
    StaffActivityOut,
    TeacherKpi,
    UserBriefOut,
)

router = APIRouter(tags=["audit"])


def _brief(
    briefs: dict[uuid.UUID, service.UserBrief], uid: uuid.UUID | None
) -> UserBriefOut | None:
    brief = briefs.get(uid) if uid else None
    return UserBriefOut.model_validate(brief) if brief else None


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
    briefs = await service.load_user_briefs(session, {i.actor_id for i in items})
    out = []
    for item in items:
        row = AuditLogOut.model_validate(item)
        row.actor = _brief(briefs, item.actor_id)
        out.append(row)
    return Page(items=out, total=total)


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
    briefs = await service.load_user_briefs(session, {i.user_id for i in items})
    out = []
    for item in items:
        row = LoginHistoryOut.model_validate(item)
        row.user = _brief(briefs, item.user_id)
        out.append(row)
    return Page(items=out, total=total)


@router.get("/activity/staff", response_model=list[StaffActivityOut])
async def staff_activity(
    days: int = Query(30, ge=1, le=365),
    principal: Principal = Depends(require_permission("audit.view")),
    session: AsyncSession = Depends(get_session),
) -> list[StaffActivityOut]:
    """Who logged in when, and how active each staff member was in the last `days` days."""
    rows = await service.staff_activity(session, principal, days)
    return [
        StaffActivityOut(
            user_id=r.user.id,
            full_name=r.user.full_name,
            username=r.user.username,
            role_name=r.user.role.name,
            branch_id=r.user.branch_id,
            is_active=r.user.is_active,
            last_login_at=r.user.last_login_at,
            logins=r.logins,
            failed_logins=r.failed_logins,
            actions=r.actions,
            last_action_at=r.last_action_at,
        )
        for r in rows
    ]


@router.get("/dashboard/overview", response_model=DashboardOverview)
async def dashboard_overview(
    branch_id: uuid.UUID | None = None,
    days: int = Query(30, ge=1, le=365),
    principal: Principal = Depends(require_permission("dashboard.view")),
    session: AsyncSession = Depends(get_session),
) -> DashboardOverview:
    """Centre overview: active students and groups, assignment completion, attendance."""
    return await dashboard.overview(session, principal, branch_id, days)


@router.get("/dashboard/teachers", response_model=list[TeacherKpi])
async def dashboard_teachers(
    branch_id: uuid.UUID | None = None,
    days: int = Query(30, ge=1, le=365),
    principal: Principal = Depends(require_permission("dashboard.view")),
    session: AsyncSession = Depends(get_session),
) -> list[TeacherKpi]:
    """Per-teacher KPIs for teachers of open groups in scope (SPEC FIX-33)."""
    return await dashboard.teacher_kpis(session, principal, branch_id, days)


@router.get("/dashboard/trends", response_model=DashboardTrends)
async def dashboard_trends(
    branch_id: uuid.UUID | None = None,
    months: int = Query(6, ge=2, le=24),
    principal: Principal = Depends(require_permission("dashboard.view")),
    session: AsyncSession = Depends(get_session),
) -> DashboardTrends:
    """Monthly revenue, invoiced money, attendance and coins earned (oldest month first)."""
    return await dashboard.trends(session, principal, branch_id, months)
