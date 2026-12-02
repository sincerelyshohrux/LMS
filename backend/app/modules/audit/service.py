"""Read-only access to the audit log, login history and staff activity summaries.

There is no write/update/delete API. Visibility rules:
- the owner sees everything;
- other viewers see only their data scope (branch-scoped admins: their branch);
- non-owners never see what owners did or when owners logged in.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import PageParams, paginate
from app.core.permissions import Principal
from app.core.scope import user_scope_condition
from app.modules.access.models import DataScope, Role, UserType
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


@dataclass(frozen=True)
class UserBrief:
    id: uuid.UUID
    full_name: str
    user_type: str
    role_name: str


def _owner_ids() -> Select[Any]:
    return select(User.id).where(User.user_type == UserType.OWNER)


def _not_owner(column: Any) -> ColumnElement[bool]:
    return or_(column.is_(None), column.not_in(_owner_ids()))


async def load_user_briefs(
    session: AsyncSession, ids: set[uuid.UUID | None]
) -> dict[uuid.UUID, UserBrief]:
    real_ids = {i for i in ids if i is not None}
    if not real_ids:
        return {}
    rows = await session.execute(
        select(User.id, User.full_name, User.user_type, Role.name)
        .join(Role, Role.id == User.role_id)
        .where(User.id.in_(real_ids))
    )
    return {r[0]: UserBrief(id=r[0], full_name=r[1], user_type=r[2], role_name=r[3]) for r in rows}


async def list_audit_logs(
    session: AsyncSession, principal: Principal, filters: AuditFilters, params: PageParams
) -> tuple[list[AuditLog], int]:
    stmt = select(AuditLog)
    if principal.data_scope != DataScope.ALL:
        stmt = stmt.where(AuditLog.branch_id == principal.user.branch_id)
    if not principal.is_owner:
        stmt = stmt.where(_not_owner(AuditLog.actor_id))
    if filters.actor_id:
        stmt = stmt.where(AuditLog.actor_id == filters.actor_id)
    if filters.action:
        # "student" matches every student.* action; "student.create" matches exactly.
        if "." in filters.action:
            stmt = stmt.where(AuditLog.action == filters.action)
        else:
            stmt = stmt.where(AuditLog.action.startswith(f"{filters.action}.", autoescape=True))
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
        # Attempts on unknown identifiers have no user and therefore no branch.
        stmt = stmt.join(User, User.id == LoginHistory.user_id).where(
            User.branch_id == principal.user.branch_id
        )
    if not principal.is_owner:
        stmt = stmt.where(_not_owner(LoginHistory.user_id))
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


@dataclass(frozen=True)
class StaffActivity:
    user: User
    logins: int
    failed_logins: int
    actions: int
    last_action_at: datetime | None


async def staff_activity(
    session: AsyncSession, principal: Principal, days: int
) -> list[StaffActivity]:
    """Per staff member: last login, logins / failed logins / actions in the last `days` days."""
    since = datetime.now(UTC) - timedelta(days=days)
    logins = (
        select(
            LoginHistory.user_id.label("uid"),
            func.count().filter(LoginHistory.success.is_(True)).label("ok"),
            func.count().filter(LoginHistory.success.is_(False)).label("failed"),
        )
        .where(LoginHistory.created_at >= since, LoginHistory.user_id.is_not(None))
        .group_by(LoginHistory.user_id)
        .subquery()
    )
    actions = (
        select(
            AuditLog.actor_id.label("uid"),
            func.count().label("n"),
            func.max(AuditLog.created_at).label("last_at"),
        )
        .where(AuditLog.created_at >= since, AuditLog.actor_id.is_not(None))
        .group_by(AuditLog.actor_id)
        .subquery()
    )
    staff_types = [UserType.STAFF.value] + ([UserType.OWNER.value] if principal.is_owner else [])
    stmt = (
        select(User, logins.c.ok, logins.c.failed, actions.c.n, actions.c.last_at)
        .outerjoin(logins, logins.c.uid == User.id)
        .outerjoin(actions, actions.c.uid == User.id)
        .where(and_(User.user_type.in_(staff_types), user_scope_condition(principal)))
        .order_by(User.last_login_at.desc().nulls_last(), User.full_name)
    )
    return [
        StaffActivity(
            user=row[0],
            logins=int(row[1] or 0),
            failed_logins=int(row[2] or 0),
            actions=int(row[3] or 0),
            last_action_at=row[4],
        )
        for row in (await session.execute(stmt)).unique().all()
    ]
