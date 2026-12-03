"""Weekly timetable of running groups and clash detection.

A clash is two planned/active groups whose date ranges overlap and that meet on the same
weekday at overlapping times while sharing a teacher (any branch) or a room (same branch,
room names compared case-insensitively). Clashes are warnings: saving is never blocked,
because a centre may knowingly run a short overlap.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Principal
from app.core.scope import group_scope_condition, resolve_branch_for_create
from app.modules.academics.groups import get_group
from app.modules.academics.models import Course, Group, GroupStatus
from app.modules.academics.schemas import PersonBrief, ScheduleSlot
from app.modules.schedule.schemas import Clash, ClashCheck, GroupRef, Timetable, TimetableGroup
from app.modules.users.models import User

OPEN = (GroupStatus.PLANNED, GroupStatus.ACTIVE)


@dataclass(frozen=True)
class Plan:
    id: uuid.UUID | None
    name: str
    teacher_id: uuid.UUID
    branch_id: uuid.UUID
    room: str | None
    start_date: date
    end_date: date | None
    slots: tuple[tuple[int, time, int], ...]  # (weekday, start, minutes)


def _plan(g: Group) -> Plan:
    return Plan(
        id=g.id,
        name=g.name,
        teacher_id=g.teacher_id,
        branch_id=g.branch_id,
        room=g.room,
        start_date=g.start_date,
        end_date=g.end_date,
        slots=tuple(
            (
                int(s["weekday"]),
                time.fromisoformat(str(s["start_time"])),
                int(s["duration_minutes"]),
            )
            for s in g.schedule
        ),
    )


def _end(start: time, minutes: int) -> time:
    moment = datetime.combine(date(2000, 1, 1), start) + timedelta(minutes=minutes)
    # A lesson running past midnight is clipped to the end of the day.
    return time.max if moment.date() > date(2000, 1, 1) else moment.time()


def _dates_overlap(a: Plan, b: Plan) -> bool:
    return a.start_date <= (b.end_date or date.max) and b.start_date <= (a.end_date or date.max)


def clashes_between(a: Plan, b: Plan) -> list[Clash]:
    kinds: list[Literal["teacher", "room"]] = []
    if a.teacher_id == b.teacher_id:
        kinds.append("teacher")
    if a.room and b.room and a.branch_id == b.branch_id and a.room.casefold() == b.room.casefold():
        kinds.append("room")
    if not kinds or not _dates_overlap(a, b):
        return []
    out: list[Clash] = []
    for wa, sa, ma in a.slots:
        for wb, sb, mb in b.slots:
            if wa != wb:
                continue
            start, end = max(sa, sb), min(_end(sa, ma), _end(sb, mb))
            if start >= end:
                continue
            for kind in kinds:
                out.append(
                    Clash(
                        kind=kind,
                        weekday=wa,
                        start_time=start,
                        end_time=end,
                        first=GroupRef(id=a.id or uuid.UUID(int=0), name=a.name),
                        second=GroupRef(id=b.id or uuid.UUID(int=0), name=b.name),
                    )
                )
    return out


def find_clashes(plans: Sequence[Plan]) -> list[Clash]:
    out: list[Clash] = []
    for i, a in enumerate(plans):
        for b in plans[i + 1 :]:
            out.extend(clashes_between(a, b))
    return sorted(out, key=lambda c: (c.weekday, c.start_time, c.kind))


async def timetable(
    session: AsyncSession,
    principal: Principal,
    branch_id: uuid.UUID | None,
    teacher_id: uuid.UUID | None,
) -> Timetable:
    stmt = (
        select(Group, Course.title, User)
        .join(Course, Course.id == Group.course_id)
        .join(User, User.id == Group.teacher_id)
        .where(Group.status.in_(OPEN), group_scope_condition(principal))
        .order_by(Group.name)
    )
    if branch_id is not None:
        stmt = stmt.where(Group.branch_id == branch_id)
    if teacher_id is not None:
        stmt = stmt.where(Group.teacher_id == teacher_id)
    rows = (await session.execute(stmt)).all()
    groups = [
        TimetableGroup(
            id=g.id,
            name=g.name,
            course_title=course_title,
            teacher=PersonBrief.model_validate(teacher),
            branch_id=g.branch_id,
            room=g.room,
            status=g.status,
            start_date=g.start_date,
            end_date=g.end_date,
            schedule=[ScheduleSlot.model_validate(s) for s in g.schedule],
        )
        for g, course_title, teacher in rows
    ]
    return Timetable(groups=groups, clashes=find_clashes([_plan(g) for g, _, _ in rows]))


async def check(session: AsyncSession, principal: Principal, data: ClashCheck) -> list[Clash]:
    """Clashes the given timetable would have with every other open group of the centre."""
    if data.group_id is not None:
        branch_id = (await get_group(session, principal, data.group_id)).branch_id
    else:
        branch_id = resolve_branch_for_create(principal, data.branch_id)
    candidate = Plan(
        id=data.group_id,
        name="",
        teacher_id=data.teacher_id,
        branch_id=branch_id,
        room=data.room,
        start_date=data.start_date,
        end_date=data.end_date,
        slots=tuple((s.weekday, s.start_time, s.duration_minutes) for s in data.schedule),
    )
    others = await session.scalars(select(Group).where(Group.status.in_(OPEN)))
    out: list[Clash] = []
    for other in others:
        if other.id == data.group_id:
            continue
        out.extend(clashes_between(candidate, _plan(other)))
    return sorted(out, key=lambda c: (c.weekday, c.start_time, c.kind))
