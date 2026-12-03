"""Owner dashboard KPIs (SPEC FIX-33).

Every figure respects the viewer's data scope; centre-wide viewers may narrow it to one
branch. Window-based figures look back `days` days (Tashkent calendar for attendance).

- Assignment completion = submitted (assignment, student) pairs / (assignments whose
  deadline passed in the window x their group's active members).
- Average attendance = (present + late) / (present + late + absent), excused not counted.
- Average time to review = avg(reviewed_at - submitted_at) of versions the teacher graded
  or returned in the window (a return has no graded_at, so its update time is used).
- Ungraded = latest versions with status "submitted" in the teacher's open groups.
- Attendance on time = scheduled days (before today) of the teacher's active groups whose
  attendance was first saved on that same Tashkent day / those scheduled days.
- Releases vs plan = released lessons / expected lessons (one per held session, capped at
  the course length) over the teacher's active groups.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import ColumnElement, Date, and_, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Principal
from app.core.scope import group_scope_condition, user_scope_condition
from app.modules.academics.models import (
    OPEN_GROUP_STATUSES,
    CourseModule,
    Group,
    GroupStatus,
    GroupStudent,
    Lesson,
    LessonRelease,
    MembershipStatus,
)
from app.modules.academics.schedule import TASHKENT, scheduled_dates, sessions_held
from app.modules.access.models import DataScope, UserType
from app.modules.assignments.models import Assignment, Submission, SubmissionStatus
from app.modules.attendance.models import AttendanceMark, AttendanceSession
from app.modules.audit.schemas import (
    DashboardOverview,
    DashboardTrends,
    Ratio,
    TeacherKpi,
    TrendMonth,
)
from app.modules.payments.models import Invoice, Payment
from app.modules.rewards.models import CoinKind, CoinTransaction
from app.modules.users.models import User


def ratio(numerator: int, denominator: int) -> Ratio:
    percent = round(numerator * 100 / denominator, 1) if denominator else None
    return Ratio(numerator=numerator, denominator=denominator, percent=percent)


@dataclass(frozen=True)
class Scope:
    groups: ColumnElement[bool]
    users: ColumnElement[bool]


def _scope(principal: Principal, branch_id: uuid.UUID | None) -> Scope:
    groups = group_scope_condition(principal)
    users = user_scope_condition(principal)
    # Only centre-wide viewers choose a branch; everyone else is already limited to theirs.
    if branch_id is not None and principal.data_scope == DataScope.ALL:
        groups = and_(groups, Group.branch_id == branch_id)
        users = and_(users, User.branch_id == branch_id)
    return Scope(groups=groups, users=users)


def _today() -> date:
    return datetime.now(TASHKENT).date()


async def overview(
    session: AsyncSession, principal: Principal, branch_id: uuid.UUID | None, days: int
) -> DashboardOverview:
    scope = _scope(principal, branch_id)
    now = datetime.now(UTC)
    since = now - timedelta(days=days)
    active_group = and_(scope.groups, Group.status == GroupStatus.ACTIVE)

    students = await session.scalar(
        select(func.count())
        .select_from(User)
        .where(User.user_type == UserType.STUDENT, User.is_active.is_(True), scope.users)
    )
    groups = await session.scalar(select(func.count()).select_from(Group).where(active_group))

    due = (
        select(Assignment.id, Assignment.group_id)
        .join(Group, Group.id == Assignment.group_id)
        .where(active_group, Assignment.deadline >= since, Assignment.deadline < now)
        .subquery()
    )
    active_member = and_(
        GroupStudent.group_id == due.c.group_id, GroupStudent.status == MembershipStatus.ACTIVE
    )
    expected = await session.scalar(
        select(func.count()).select_from(due).join(GroupStudent, active_member)
    )
    submitted_pairs = (
        select(Submission.assignment_id, Submission.student_id)
        .distinct()
        .join(due, due.c.id == Submission.assignment_id)
        .join(GroupStudent, and_(active_member, GroupStudent.student_id == Submission.student_id))
        .subquery()
    )
    submitted = await session.scalar(select(func.count()).select_from(submitted_pairs))

    since_day = _today() - timedelta(days=days)
    marks = dict(
        (
            await session.execute(
                select(AttendanceMark.status, func.count())
                .join(AttendanceSession, AttendanceSession.id == AttendanceMark.session_id)
                .join(Group, Group.id == AttendanceSession.group_id)
                .where(active_group, AttendanceSession.session_date > since_day)
                .group_by(AttendanceMark.status)
            )
        ).all()
    )
    attended = int(marks.get("present", 0)) + int(marks.get("late", 0))
    countable = attended + int(marks.get("absent", 0))

    return DashboardOverview(
        days=days,
        active_students=int(students or 0),
        active_groups=int(groups or 0),
        assignment_completion=ratio(int(submitted or 0), int(expected or 0)),
        attendance=ratio(attended, countable),
    )


@dataclass
class _Acc:
    user: User
    active_groups: int = 0
    reviews: int = 0
    review_seconds: float = 0.0
    ungraded: int = 0
    on_time: int = 0
    held: int = 0
    released: int = 0
    expected: int = 0


async def teacher_kpis(
    session: AsyncSession, principal: Principal, branch_id: uuid.UUID | None, days: int
) -> list[TeacherKpi]:
    scope = _scope(principal, branch_id)
    groups = list(
        (
            await session.scalars(
                select(Group).where(scope.groups, Group.status.in_(OPEN_GROUP_STATUSES))
            )
        ).all()
    )
    teacher_ids = {g.teacher_id for g in groups}
    if not teacher_ids:
        return []
    users = (await session.scalars(select(User).where(User.id.in_(teacher_ids)))).all()
    acc = {u.id: _Acc(user=u) for u in users}
    open_ids = [g.id for g in groups]
    teacher_of = {g.id: g.teacher_id for g in groups}

    # Reviews (grades and returns) made by each teacher in the window.
    reviewed_at = func.coalesce(Submission.graded_at, Submission.updated_at)
    since = datetime.now(UTC) - timedelta(days=days)
    for uid, n, seconds in (
        await session.execute(
            select(
                Submission.graded_by,
                func.count(),
                func.sum(func.extract("epoch", reviewed_at - Submission.submitted_at)),
            )
            .where(
                Submission.graded_by.in_(list(acc)),
                Submission.status.in_([SubmissionStatus.GRADED, SubmissionStatus.RETURNED]),
                reviewed_at >= since,
            )
            .group_by(Submission.graded_by)
        )
    ).all():
        if uid is not None:
            acc[uid].reviews = int(n)
            acc[uid].review_seconds = float(seconds or 0)

    # Latest versions still waiting for a grade, per group.
    latest = (
        select(
            Submission.assignment_id,
            Submission.student_id,
            func.max(Submission.version).label("version"),
        )
        .group_by(Submission.assignment_id, Submission.student_id)
        .subquery()
    )
    for gid, n in (
        await session.execute(
            select(Assignment.group_id, func.count())
            .select_from(Submission)
            .join(
                latest,
                and_(
                    latest.c.assignment_id == Submission.assignment_id,
                    latest.c.student_id == Submission.student_id,
                    latest.c.version == Submission.version,
                ),
            )
            .join(Assignment, Assignment.id == Submission.assignment_id)
            .where(
                Submission.status == SubmissionStatus.SUBMITTED,
                Assignment.group_id.in_(open_ids),
            )
            .group_by(Assignment.group_id)
        )
    ).all():
        acc[teacher_of[gid]].ungraded += int(n)

    active = [g for g in groups if g.status == GroupStatus.ACTIVE]
    if active:
        await _attendance_and_releases(session, active, acc, days)

    return sorted(
        (
            TeacherKpi(
                teacher_id=a.user.id,
                full_name=a.user.full_name,
                branch_id=a.user.branch_id,
                active_groups=a.active_groups,
                reviews=a.reviews,
                avg_review_hours=round(a.review_seconds / a.reviews / 3600, 2)
                if a.reviews
                else None,
                ungraded=a.ungraded,
                attendance_on_time=ratio(a.on_time, a.held),
                releases_vs_plan=ratio(a.released, a.expected),
            )
            for a in acc.values()
        ),
        key=lambda k: k.full_name.lower(),
    )


async def _attendance_and_releases(
    session: AsyncSession, groups: list[Group], acc: dict[uuid.UUID, _Acc], days: int
) -> None:
    ids = [g.id for g in groups]
    today = _today()
    window_start = today - timedelta(days=days)

    # Day each session was first saved, in Tashkent time.
    created: dict[tuple[uuid.UUID, date], date] = {
        (gid, day): at.astimezone(TASHKENT).date()
        for gid, day, at in (
            await session.execute(
                select(
                    AttendanceSession.group_id,
                    AttendanceSession.session_date,
                    AttendanceSession.created_at,
                ).where(
                    AttendanceSession.group_id.in_(ids),
                    AttendanceSession.session_date >= window_start,
                )
            )
        ).all()
    }
    released = dict(
        (
            await session.execute(
                select(LessonRelease.group_id, func.count())
                .where(LessonRelease.group_id.in_(ids))
                .group_by(LessonRelease.group_id)
            )
        ).all()
    )
    course_lessons = dict(
        (
            await session.execute(
                select(CourseModule.course_id, func.count(Lesson.id))
                .join(Lesson, Lesson.module_id == CourseModule.id)
                .where(CourseModule.course_id.in_({g.course_id for g in groups}))
                .group_by(CourseModule.course_id)
            )
        ).all()
    )

    for g in groups:
        a = acc[g.teacher_id]
        a.active_groups += 1
        last = today - timedelta(days=1)
        if g.end_date is not None:
            last = min(last, g.end_date)
        for day in scheduled_dates(g.schedule, max(g.start_date, window_start), last):
            a.held += 1
            if created.get((g.id, day)) == day:
                a.on_time += 1
        total = int(course_lessons.get(g.course_id, 0))
        a.released += int(released.get(g.id, 0))
        a.expected += min(sessions_held(g.schedule, g.start_date, g.end_date), total)


# ---------------------------------------------------------------------------
# Monthly trends
# ---------------------------------------------------------------------------


def _months_back(months: int) -> list[date]:
    first = _today().replace(day=1)
    out = [first]
    for _ in range(months - 1):
        first = (first - timedelta(days=1)).replace(day=1)
        out.append(first)
    return out[::-1]


def _local_month(column: Any) -> Any:
    """The Tashkent calendar month (first day) of a timestamptz column."""
    return cast(func.date_trunc("month", func.timezone("Asia/Tashkent", column)), Date)


async def trends(
    session: AsyncSession, principal: Principal, branch_id: uuid.UUID | None, months: int
) -> DashboardTrends:
    """Per month: revenue, invoiced, attendance and coins earned, oldest first."""
    scope = _scope(principal, branch_id)
    periods = _months_back(months)
    start = periods[0]
    start_at = datetime.combine(start, time.min, tzinfo=TASHKENT)

    revenue: dict[date, int] = {}
    invoiced: dict[date, int] = {}
    money = principal.has("payment.view")
    if money:
        month = _local_month(Payment.paid_at).label("m")
        revenue = {
            m: int(v)
            for m, v in await session.execute(
                select(month, func.sum(Payment.amount))
                .join(Invoice, Invoice.id == Payment.invoice_id)
                .join(Group, Group.id == Invoice.group_id)
                .where(scope.groups, Payment.voided_at.is_(None), Payment.paid_at >= start_at)
                .group_by(month)
            )
        }
        invoiced = {
            m: int(v)
            for m, v in await session.execute(
                select(Invoice.period, func.sum(Invoice.amount - Invoice.discount))
                .join(Group, Group.id == Invoice.group_id)
                .where(scope.groups, Invoice.cancelled_at.is_(None), Invoice.period >= start)
                .group_by(Invoice.period)
            )
        }

    day_month = cast(func.date_trunc("month", AttendanceSession.session_date), Date).label("m")
    marks: dict[date, dict[str, int]] = {}
    for m, status, n in await session.execute(
        select(day_month, AttendanceMark.status, func.count())
        .join(AttendanceSession, AttendanceSession.id == AttendanceMark.session_id)
        .join(Group, Group.id == AttendanceSession.group_id)
        .where(scope.groups, AttendanceSession.session_date >= start)
        .group_by(day_month, AttendanceMark.status)
    ):
        marks.setdefault(m, {})[status] = int(n)

    coin_month = _local_month(CoinTransaction.created_at).label("m")
    coins = {
        m: int(v)
        for m, v in await session.execute(
            select(coin_month, func.sum(CoinTransaction.amount))
            .join(Group, Group.id == CoinTransaction.group_id)
            .where(
                scope.groups,
                CoinTransaction.kind.in_([CoinKind.AWARD, CoinKind.REVOKE]),
                CoinTransaction.created_at >= start_at,
            )
            .group_by(coin_month)
        )
    }

    out: list[TrendMonth] = []
    for m in periods:
        counts = marks.get(m, {})
        attended = counts.get("present", 0) + counts.get("late", 0)
        out.append(
            TrendMonth(
                month=m,
                revenue=revenue.get(m, 0) if money else None,
                invoiced=invoiced.get(m, 0) if money else None,
                attendance=ratio(attended, attended + counts.get("absent", 0)).percent,
                coins_earned=coins.get(m, 0),
            )
        )
    return DashboardTrends(months=out)
