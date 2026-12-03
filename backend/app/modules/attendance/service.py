"""Attendance marking and statistics.

"Today" is the calendar day in Asia/Tashkent. Teachers mark today; past days need
`attendance.edit_past`; future days are never accepted. Extra (unscheduled) days are fine.
"""

import uuid
from collections.abc import Iterable
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.errors import AppError, BadRequest, Conflict, Forbidden
from app.core.permissions import Principal
from app.modules.academics.groups import _active_group_ids, assert_student, get_group
from app.modules.academics.models import (
    OPEN_GROUP_STATUSES,
    Group,
    GroupStudent,
    MembershipStatus,
)
from app.modules.academics.schedule import TASHKENT
from app.modules.academics.schemas import PersonBrief
from app.modules.attendance.models import AttendanceMark, AttendanceSession, AttendanceStatus
from app.modules.attendance.schemas import (
    AttendanceCounts,
    DayAttendanceOut,
    DayMarksIn,
    DayRosterRow,
    GroupAttendanceOut,
    GroupRef,
    MyGroupAttendance,
    MyMark,
    StudentAttendanceRow,
)
from app.modules.rewards import auto as auto_coins
from app.modules.rewards.models import CoinReason
from app.modules.users.models import User


def today_tashkent(now: datetime | None = None) -> date:
    return (now or datetime.now(TASHKENT)).astimezone(TASHKENT).date()


def counts_of(statuses: Iterable[str | None]) -> AttendanceCounts:
    counts = AttendanceCounts()
    for status in statuses:
        if status is not None:
            setattr(counts, status, getattr(counts, status) + 1)
    countable = counts.present + counts.late + counts.absent
    if countable:
        counts.percent = round((counts.present + counts.late) * 100 / countable, 1)
    return counts


def _lock_reason(principal: Principal, group: Group, day: date) -> str | None:
    """Why `principal` cannot mark `day` in `group`, or None when they can."""
    today = today_tashkent()
    if day > today:
        return "DATE_IN_FUTURE"
    if day < group.start_date:
        return "DATE_BEFORE_START"
    if group.status not in OPEN_GROUP_STATUSES:
        return "GROUP_CLOSED"
    if not principal.has("attendance.mark"):
        return "NO_PERMISSION"
    if day < today and not principal.has("attendance.edit_past"):
        return "EDIT_PAST_FORBIDDEN"
    return None


_LOCK_ERRORS: dict[str, tuple[type[AppError], str]] = {
    "DATE_IN_FUTURE": (BadRequest, "Attendance cannot be marked for a future date"),
    "DATE_BEFORE_START": (BadRequest, "The date is before the group start date"),
    "GROUP_CLOSED": (Conflict, "The group is finished or archived"),
    "NO_PERMISSION": (Forbidden, "You cannot mark attendance"),
    "EDIT_PAST_FORBIDDEN": (Forbidden, "Only today's attendance can be changed"),
}


async def _members(session: AsyncSession, group_id: uuid.UUID) -> dict[uuid.UUID, str]:
    """Current membership status per student (the latest membership row wins)."""
    rows = (
        await session.execute(
            select(GroupStudent.student_id, GroupStudent.status)
            .where(GroupStudent.group_id == group_id)
            .order_by(GroupStudent.joined_at)
        )
    ).all()
    return {student_id: status for student_id, status in rows}


async def _people(session: AsyncSession, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, User]:
    id_list = list(set(ids))
    if not id_list:
        return {}
    users = (await session.scalars(select(User).where(User.id.in_(id_list)))).all()
    return {u.id: u for u in users}


def _sorted_people(people: dict[uuid.UUID, User]) -> list[User]:
    return sorted(people.values(), key=lambda u: (u.full_name.lower(), str(u.id)))


async def _session_for(
    session: AsyncSession, group_id: uuid.UUID, day: date
) -> AttendanceSession | None:
    return await session.scalar(
        select(AttendanceSession).where(
            AttendanceSession.group_id == group_id, AttendanceSession.session_date == day
        )
    )


async def _day_marks(
    session: AsyncSession, att: AttendanceSession | None
) -> dict[uuid.UUID, AttendanceMark]:
    if att is None:
        return {}
    marks = (
        await session.scalars(select(AttendanceMark).where(AttendanceMark.session_id == att.id))
    ).all()
    return {m.student_id: m for m in marks}


async def get_day(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID, day: date
) -> DayAttendanceOut:
    group = await get_group(session, principal, group_id)
    att = await _session_for(session, group.id, day)
    marks = await _day_marks(session, att)
    members = await _members(session, group.id)
    # Roster: current active members plus anyone already marked that day.
    ids = {sid for sid, st in members.items() if st == MembershipStatus.ACTIVE} | set(marks)
    people = await _people(session, ids)
    reason = _lock_reason(principal, group, day)
    return DayAttendanceOut(
        date=day,
        today=today_tashkent(),
        session_exists=att is not None,
        can_edit=reason is None,
        locked_reason=reason,
        rows=[
            DayRosterRow(
                student=PersonBrief.model_validate(user),
                membership_status=members.get(user.id),
                status=marks[user.id].status if user.id in marks else None,
                marked_at=marks[user.id].marked_at if user.id in marks else None,
            )
            for user in _sorted_people(people)
        ],
    )


async def save_day(
    session: AsyncSession,
    principal: Principal,
    group_id: uuid.UUID,
    day: date,
    data: DayMarksIn,
) -> DayAttendanceOut:
    group = await get_group(session, principal, group_id)
    reason = _lock_reason(principal, group, day)
    if reason is not None:
        error, message = _LOCK_ERRORS[reason]
        raise error(reason, message)

    att = await _session_for(session, group.id, day)
    existing = await _day_marks(session, att)
    members = await _members(session, group.id)
    for mark in data.marks:
        if members.get(mark.student_id) != MembershipStatus.ACTIVE and (
            mark.student_id not in existing
        ):
            raise BadRequest(
                "STUDENT_NOT_IN_GROUP",
                "Every student must be an active member of the group",
                details={"student_id": str(mark.student_id)},
            )

    actor = principal.user.id
    if att is None:
        # Concurrent first saves race on the unique (group, date); the loser reuses the row.
        await session.execute(
            insert(AttendanceSession)
            .values(group_id=group.id, session_date=day, created_by=actor)
            .on_conflict_do_nothing(constraint="uq_attendance_sessions_group_date")
        )
        att = (
            await session.scalars(
                select(AttendanceSession).where(
                    AttendanceSession.group_id == group.id, AttendanceSession.session_date == day
                )
            )
        ).one()

    changes: dict[str, dict[str, str | None]] = {}
    now = datetime.now(TASHKENT)
    for mark in data.marks:
        current = existing.get(mark.student_id)
        previous = current.status if current is not None else None
        if current is None:
            session.add(
                AttendanceMark(
                    session_id=att.id,
                    student_id=mark.student_id,
                    status=mark.status,
                    marked_by=actor,
                    marked_at=now,
                )
            )
        elif current.status != mark.status:
            current.status = mark.status
            current.marked_by = actor
            current.marked_at = now
        else:
            continue
        changes[str(mark.student_id)] = {"from": previous, "to": mark.status}

    await _auto_coins(session, group, att.id, day, changes)
    if changes:
        record_audit(
            session,
            actor_id=actor,
            action="attendance.mark",
            entity_type="attendance_session",
            entity_id=att.id,
            branch_id=group.branch_id,
            changes={"group_id": str(group.id), "date": day.isoformat(), "marks": changes},
        )
    await session.commit()
    return await get_day(session, principal, group_id, day)


async def _auto_coins(
    session: AsyncSession,
    group: Group,
    session_id: uuid.UUID,
    day: date,
    changes: dict[str, dict[str, str | None]],
) -> None:
    """Give (or take back) the automatic coins for coming to class on time."""
    if not changes:
        return
    rules = await auto_coins.active_rules(session, group)
    if rules is None or not rules.attendance:
        return
    for student, change in changes.items():
        if AttendanceStatus.PRESENT not in (change["from"], change["to"]):
            continue
        await auto_coins.sync(
            session,
            group=group,
            student_id=uuid.UUID(student),
            source=f"att:{session_id}:{student}",
            reason=CoinReason.ATTENDANCE,
            amount=rules.attendance,
            earned=change["to"] == AttendanceStatus.PRESENT,
            note=day.strftime("%d.%m.%Y"),
        )


async def group_matrix(
    session: AsyncSession,
    principal: Principal,
    group_id: uuid.UUID,
    date_from: date | None,
    date_to: date | None,
) -> GroupAttendanceOut:
    group = await get_group(session, principal, group_id)
    stmt = select(AttendanceSession).where(AttendanceSession.group_id == group.id)
    if date_from is not None:
        stmt = stmt.where(AttendanceSession.session_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(AttendanceSession.session_date <= date_to)
    sessions = list((await session.scalars(stmt.order_by(AttendanceSession.session_date))).all())
    index = {s.id: i for i, s in enumerate(sessions)}

    grid: dict[uuid.UUID, list[str | None]] = {}
    if sessions:
        marks = (
            await session.execute(
                select(
                    AttendanceMark.session_id, AttendanceMark.student_id, AttendanceMark.status
                ).where(AttendanceMark.session_id.in_(list(index)))
            )
        ).all()
        for session_id, student_id, status in marks:
            row = grid.setdefault(student_id, [None] * len(sessions))
            row[index[session_id]] = status

    members = await _members(session, group.id)
    ids = {sid for sid, st in members.items() if st != MembershipStatus.LEFT} | set(grid)
    people = await _people(session, ids)
    return GroupAttendanceOut(
        sessions=[s.session_date for s in sessions],
        students=[
            StudentAttendanceRow(
                student=PersonBrief.model_validate(user),
                membership_status=members.get(user.id),
                marks=grid.get(user.id, [None] * len(sessions)),
                counts=counts_of(grid.get(user.id, [])),
            )
            for user in _sorted_people(people)
        ],
    )


async def my_attendance(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID | None
) -> list[MyGroupAttendance]:
    """The student's marks in each group they are currently active in."""
    student = assert_student(principal)
    stmt = select(Group).where(Group.id.in_(_active_group_ids(student.id))).order_by(Group.name)
    if group_id is not None:
        stmt = stmt.where(Group.id == group_id)
    groups = list((await session.scalars(stmt)).all())
    if not groups:
        return []

    rows = (
        await session.execute(
            select(
                AttendanceSession.group_id, AttendanceSession.session_date, AttendanceMark.status
            )
            .join(AttendanceMark, AttendanceMark.session_id == AttendanceSession.id)
            .where(
                AttendanceMark.student_id == student.id,
                AttendanceSession.group_id.in_([g.id for g in groups]),
            )
            .order_by(AttendanceSession.session_date.desc())
        )
    ).all()
    per_group: dict[uuid.UUID, list[MyMark]] = {g.id: [] for g in groups}
    for gid, day, status in rows:
        per_group[gid].append(MyMark(date=day, status=status))
    return [
        MyGroupAttendance(
            group=GroupRef(id=g.id, name=g.name),
            counts=counts_of(m.status for m in per_group[g.id]),
            marks=per_group[g.id],
        )
        for g in groups
    ]
