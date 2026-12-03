"""Coin rankings: who earned the most coins, centre-wide, per group, or this month.

"Earned" counts awards minus revoked awards; spending coins on prizes never lowers a
student's place, so saving and spending are both fine.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Forbidden
from app.core.permissions import Principal
from app.core.scope import user_scope_condition
from app.modules.academics.groups import assert_student, get_group
from app.modules.academics.models import Course, Group, GroupStudent, MembershipStatus
from app.modules.academics.schedule import TASHKENT
from app.modules.academics.schemas import PersonBrief
from app.modules.rewards.models import CoinKind, CoinTransaction
from app.modules.rewards.schemas import (
    GroupBoard,
    Leaderboard,
    LeaderPeriodLiteral,
    LeaderRow,
)
from app.modules.rewards.service import _balances, _people, require_enabled
from app.modules.users.models import User

EARNED = func.sum(CoinTransaction.amount).label("earned")


def month_start(now: datetime | None = None) -> datetime:
    """Start of the current Tashkent calendar month, in UTC."""
    local = (now or datetime.now(TASHKENT)).astimezone(TASHKENT)
    return local.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)


def _earned_stmt(period: LeaderPeriodLiteral) -> Select[uuid.UUID, int]:
    stmt = select(CoinTransaction.student_id, EARNED).where(
        CoinTransaction.kind.in_([CoinKind.AWARD, CoinKind.REVOKE])
    )
    if period == "month":
        stmt = stmt.where(CoinTransaction.created_at >= month_start())
    return stmt


def ranked(rows: Sequence[tuple[uuid.UUID, int]]) -> list[tuple[int, uuid.UUID, int]]:
    """Competition ranking (1, 1, 3) over rows already sorted by earned, highest first."""
    out: list[tuple[int, uuid.UUID, int]] = []
    for i, (sid, earned) in enumerate(rows):
        rank = out[-1][0] if out and out[-1][2] == earned else i + 1
        out.append((rank, sid, earned))
    return out


async def leaderboard(
    session: AsyncSession,
    principal: Principal,
    period: LeaderPeriodLiteral,
    group_id: uuid.UUID | None,
    limit: int,
) -> Leaderboard:
    """Staff view, limited to the students the principal may see."""
    if not (principal.has("coin.award") or principal.has("reward.manage")):
        raise Forbidden("PERMISSION_DENIED", "You do not have permission")
    await require_enabled(session)
    stmt = (
        _earned_stmt(period)
        .join(User, User.id == CoinTransaction.student_id)
        .where(User.is_active, user_scope_condition(principal))
    )
    if group_id is not None:
        group = await get_group(session, principal, group_id)
        stmt = stmt.where(CoinTransaction.group_id == group.id)
    stmt = (
        stmt.group_by(CoinTransaction.student_id)
        .having(EARNED > 0)
        .order_by(EARNED.desc(), CoinTransaction.student_id)
        .limit(limit)
    )
    rows = [(sid, int(e)) for sid, e in (await session.execute(stmt)).all()]
    people = await _people(session, [sid for sid, _ in rows])
    balances = await _balances(session, [sid for sid, _ in rows])
    return Leaderboard(
        period=period,
        group_id=group_id,
        rows=[
            LeaderRow(
                rank=rank,
                student=PersonBrief.model_validate(people[sid]),
                earned=earned,
                balance=balances.get(sid, 0),
            )
            for rank, sid, earned in ranked(rows)
            if sid in people
        ],
    )


async def my_boards(
    session: AsyncSession, principal: Principal, period: LeaderPeriodLiteral, top: int = 10
) -> list[GroupBoard]:
    """For each of the student's groups: the top classmates and the student's own place."""
    student = assert_student(principal)
    await require_enabled(session)
    groups = (
        await session.execute(
            select(Group, Course.title)
            .join(Course, Course.id == Group.course_id)
            .join(GroupStudent, GroupStudent.group_id == Group.id)
            .where(
                GroupStudent.student_id == student.id,
                GroupStudent.status == MembershipStatus.ACTIVE,
            )
            .order_by(Group.name)
        )
    ).all()
    boards: list[GroupBoard] = []
    for group, course_title in groups:
        members = select(GroupStudent.student_id).where(
            GroupStudent.group_id == group.id, GroupStudent.status != MembershipStatus.LEFT
        )
        stmt = (
            _earned_stmt(period)
            .where(CoinTransaction.group_id == group.id, CoinTransaction.student_id.in_(members))
            .group_by(CoinTransaction.student_id)
            .having(EARNED > 0)
            .order_by(EARNED.desc(), CoinTransaction.student_id)
        )
        all_rows = ranked([(sid, int(e)) for sid, e in (await session.execute(stmt)).all()])
        mine = next((r for r in all_rows if r[1] == student.id), None)
        shown = all_rows[:top]
        people = await _people(session, [sid for _, sid, _ in shown])
        boards.append(
            GroupBoard(
                group_id=group.id,
                group_name=group.name,
                course_title=course_title,
                rows=[
                    LeaderRow(
                        rank=rank,
                        student=PersonBrief.model_validate(people[sid]),
                        earned=earned,
                        balance=None,
                    )
                    for rank, sid, earned in shown
                    if sid in people
                ],
                my_rank=mine[0] if mine else None,
                my_earned=mine[2] if mine else 0,
            )
        )
    return boards
