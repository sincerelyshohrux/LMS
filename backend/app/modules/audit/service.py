"""Read-only access to the audit log and login history. There is no write/update/delete API."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import PageParams, paginate
from app.core.permissions import Principal
from app.modules.access.models import DataScope
from app.modules.audit.models import AuditLog, LoginHistory
from app.modules.users.models import User


@dataclass(frozen=True)
class AuditFilters:
    actor_id: uuid.UUID | None = None
    action: str | None = None
    entity_type: str | None = None
    entity_id: str | None = None
    branch_id: uuid.UUID | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None


async def list_audit_logs(
    session: AsyncSession, principal: Principal, filters: AuditFilters, params: PageParams
) -> tuple[list[AuditLog], int]:
    stmt = select(AuditLog)
    if principal.data_scope != DataScope.ALL:
        stmt = stmt.where(AuditLog.branch_id == principal.user.branch_id)
    if filters.actor_id:
        stmt = stmt.where(AuditLog.actor_id == filters.actor_id)
    if filters.action:
        # "student" matches every student.* action; "student.create" matches exactly.
        if "." in filters.action:
            stmt = stmt.where(AuditLog.action == filters.action)
        else:
            stmt = stmt.where(AuditLog.action.startswith(f"{filters.action}."))
    if filters.entity_type:
        stmt = stmt.where(AuditLog.entity_type == filters.entity_type)
    if filters.entity_id:
        stmt = stmt.where(AuditLog.entity_id == filters.entity_id)
    if filters.branch_id:
        stmt = stmt.where(AuditLog.branch_id == filters.branch_id)
    if filters.date_from:
        stmt = stmt.where(AuditLog.created_at >= filters.date_from)
    if filters.date_to:
        stmt = stmt.where(AuditLog.created_at < filters.date_to)
    stmt = stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    return await paginate(session, stmt, params)


async def list_login_history(
    session: AsyncSession,
    principal: Principal,
    params: PageParams,
    user_id: uuid.UUID | None = None,
    success: bool | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> tuple[list[LoginHistory], int]:
    stmt = select(LoginHistory)
    if principal.data_scope != DataScope.ALL:
        stmt = stmt.join(User, User.id == LoginHistory.user_id).where(
            User.branch_id == principal.user.branch_id
        )
    if user_id:
        stmt = stmt.where(LoginHistory.user_id == user_id)
    if success is not None:
        stmt = stmt.where(LoginHistory.success == success)
    if date_from:
        stmt = stmt.where(LoginHistory.created_at >= date_from)
    if date_to:
        stmt = stmt.where(LoginHistory.created_at < date_to)
    stmt = stmt.order_by(LoginHistory.created_at.desc(), LoginHistory.id.desc())
    return await paginate(session, stmt, params)
