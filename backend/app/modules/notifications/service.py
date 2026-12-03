"""Creating and reading notifications.

`notify` only adds rows to the caller's session, so a notification is saved in the same
transaction as the change it reports and disappears with it on rollback.
"""

import uuid
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import NotFound
from app.core.pagination import PageParams, paginate
from app.core.permissions import Principal, compute_permissions
from app.modules.academics.models import GroupStudent, MembershipStatus
from app.modules.access.models import DataScope, UserType
from app.modules.notifications.models import Notification
from app.modules.notifications.schemas import NotificationOut, NotificationPage
from app.modules.users.models import User


def notify(
    session: AsyncSession,
    user_ids: Iterable[uuid.UUID | None],
    kind: str,
    data: dict[str, Any],
    link: str | None = None,
    *,
    skip: uuid.UUID | None = None,
) -> None:
    """Queue one notification per distinct recipient (except `skip`, usually the actor)."""
    for uid in {u for u in user_ids if u is not None and u != skip}:
        session.add(Notification(user_id=uid, kind=kind, data=data, link=link))


async def active_student_ids(session: AsyncSession, group_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        await session.scalars(
            select(GroupStudent.student_id).where(
                GroupStudent.group_id == group_id,
                GroupStudent.status == MembershipStatus.ACTIVE,
            )
        )
    )


async def staff_with(
    session: AsyncSession, permission: str, branch_id: uuid.UUID | None
) -> list[uuid.UUID]:
    """Active staff holding `permission` whose data scope covers `branch_id`."""
    users = (
        await session.scalars(
            select(User).where(User.is_active, User.user_type != UserType.STUDENT)
        )
    ).all()
    out: list[uuid.UUID] = []
    for user in users:
        scope = DataScope.ALL if user.is_owner else DataScope(user.role.data_scope)
        if scope == DataScope.BRANCH and user.branch_id != branch_id:
            continue
        if scope not in (DataScope.ALL, DataScope.BRANCH):
            continue
        if permission in await compute_permissions(session, user):
            out.append(user.id)
    return out


async def unread_count(session: AsyncSession, principal: Principal) -> int:
    total = await session.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == principal.id, Notification.read_at.is_(None))
    )
    return int(total or 0)


async def list_mine(
    session: AsyncSession, principal: Principal, params: PageParams
) -> NotificationPage:
    stmt = (
        select(Notification)
        .where(Notification.user_id == principal.id)
        .order_by(Notification.created_at.desc(), Notification.id)
    )
    items, total = await paginate(session, stmt, params)
    return NotificationPage(
        items=[NotificationOut.model_validate(n) for n in items],
        total=total,
        unread=await unread_count(session, principal),
    )


async def mark_read(
    session: AsyncSession, principal: Principal, notification_id: uuid.UUID
) -> NotificationOut:
    item = await session.scalar(
        select(Notification).where(
            Notification.id == notification_id, Notification.user_id == principal.id
        )
    )
    if item is None:
        raise NotFound("NOTIFICATION_NOT_FOUND", "Notification not found")
    if item.read_at is None:
        item.read_at = datetime.now(UTC)
        await session.commit()
        await session.refresh(item)
    return NotificationOut.model_validate(item)


async def mark_all_read(session: AsyncSession, principal: Principal) -> int:
    result = await session.execute(
        update(Notification)
        .where(Notification.user_id == principal.id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    await session.commit()
    return int(getattr(result, "rowcount", 0) or 0)


async def purge_old(session: AsyncSession, now: datetime | None = None) -> int:
    cutoff = (now or datetime.now(UTC)) - timedelta(days=get_settings().notification_retention_days)
    result = await session.execute(delete(Notification).where(Notification.created_at < cutoff))
    await session.commit()
    return int(getattr(result, "rowcount", 0) or 0)
