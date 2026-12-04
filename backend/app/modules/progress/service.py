"""One student's progress: attendance, homework and quiz results per group and per month.

- Attendance = (present + late) / (present + late + absent); excused days do not count.
- Homework: assignments of the group whose deadline passed or that the student submitted
  count as due; the result of one is the latest version's score / max score when graded.
- Quizzes: published quizzes that closed or that the student attempted count as due; the
  result of one is the best finished attempt.
- Months use the Tashkent calendar: lesson day, grading time, quiz submission time.
- Staff see only the groups in their scope (a teacher: their own groups); a student sees
  their own progress.
"""

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Principal
from app.core.scope import group_scope_condition
from app.modules.academics.groups import assert_student
from app.modules.academics.models import Course, Group, GroupStudent
from app.modules.academics.schedule import TASHKENT
from app.modules.academics.schemas import PersonBrief
from app.modules.assignments.models import Assignment, Submission, SubmissionStatus
from app.modules.attendance.models import AttendanceMark, AttendanceSession
from app.modules.audit.dashboard import ratio
from app.modules.progress.schemas import GroupProgress, MonthProgress, ScoreSummary, StudentProgress
from app.modules.quizzes.models import Quiz, QuizAttempt, QuizStatus
from app.modules.rewards.models import CoinKind, CoinTransaction
from app.modules.users.models import User
from app.modules.users.service import get_student_in_scope


def _avg(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 1) if values else None


def _month(moment: datetime) -> date:
    return moment.astimezone(TASHKENT).date().replace(day=1)


def _months_back(months: int) -> list[date]:
    first = datetime.now(TASHKENT).date().replace(day=1)
    out = [first]
    for _ in range(months - 1):
        first = (first - timedelta(days=1)).replace(day=1)
        out.append(first)
    return out[::-1]


async def staff_view(
    session: AsyncSession, principal: Principal, student_id: uuid.UUID, months: int
) -> StudentProgress:
    student = await get_student_in_scope(session, principal, student_id)
    return await _build(session, student, group_scope_condition(principal), months)


async def my_progress(session: AsyncSession, principal: Principal, months: int) -> StudentProgress:
    student = assert_student(principal)
    return await _build(session, student, Group.id.is_not(None), months)


async def _build(
    session: AsyncSession, student: User, group_condition: ColumnElement[bool], months: int
) -> StudentProgress:
    rows = (
        await session.execute(
            select(GroupStudent, Group, Course.title)
            .join(Group, Group.id == GroupStudent.group_id)
            .join(Course, Course.id == Group.course_id)
            .where(GroupStudent.student_id == student.id, group_condition)
            .order_by(Group.start_date.desc(), Group.name)
        )
    ).all()
    group_ids = [g.id for _, g, _ in rows]
    now = datetime.now(UTC)
    periods = _months_back(months)
    start = periods[0]

    # Attendance per group and per month.
    att_group: dict[uuid.UUID, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    att_month: dict[date, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    if group_ids:
        for gid, day, status in await session.execute(
            select(
                AttendanceSession.group_id, AttendanceSession.session_date, AttendanceMark.status
            )
            .join(AttendanceMark, AttendanceMark.session_id == AttendanceSession.id)
            .where(
                AttendanceSession.group_id.in_(group_ids),
                AttendanceMark.student_id == student.id,
            )
        ):
            att_group[gid][status] += 1
            if day >= start:
                att_month[day.replace(day=1)][status] += 1

    # Homework: latest version per assignment.
    hw_due: dict[uuid.UUID, int] = defaultdict(int)
    hw_done: dict[uuid.UUID, int] = defaultdict(int)
    hw_scores: dict[uuid.UUID, list[float]] = defaultdict(list)
    hw_month: dict[date, list[float]] = defaultdict(list)
    if group_ids:
        latest = (
            select(
                Submission.assignment_id,
                func.max(Submission.version).label("version"),
            )
            .where(Submission.student_id == student.id)
            .group_by(Submission.assignment_id)
            .subquery()
        )
        last = (
            select(Submission)
            .join(
                latest,
                and_(
                    latest.c.assignment_id == Submission.assignment_id,
                    latest.c.version == Submission.version,
                ),
            )
            .where(Submission.student_id == student.id)
            .subquery()
        )
        for a, sub_status, score, graded_at in await session.execute(
            select(Assignment, last.c.status, last.c.score, last.c.graded_at)
            .outerjoin(last, last.c.assignment_id == Assignment.id)
            .where(
                Assignment.group_id.in_(group_ids),
                or_(Assignment.deadline < now, last.c.status.is_not(None)),
            )
        ):
            hw_due[a.group_id] += 1
            if sub_status is not None:
                hw_done[a.group_id] += 1
            if sub_status == SubmissionStatus.GRADED and score is not None and a.max_score:
                percent = score * 100 / a.max_score
                hw_scores[a.group_id].append(percent)
                if graded_at is not None and _month(graded_at) >= start:
                    hw_month[_month(graded_at)].append(percent)

    # Quizzes: best finished attempt per quiz.
    qz_due: dict[uuid.UUID, int] = defaultdict(int)
    qz_done: dict[uuid.UUID, int] = defaultdict(int)
    qz_scores: dict[uuid.UUID, list[float]] = defaultdict(list)
    qz_month: dict[date, list[float]] = defaultdict(list)
    if group_ids:
        quizzes = (
            await session.scalars(
                select(Quiz).where(
                    Quiz.group_id.in_(group_ids), Quiz.status == QuizStatus.PUBLISHED
                )
            )
        ).all()
        attempts: dict[uuid.UUID, list[QuizAttempt]] = defaultdict(list)
        if quizzes:
            for at in await session.scalars(
                select(QuizAttempt).where(
                    QuizAttempt.quiz_id.in_([q.id for q in quizzes]),
                    QuizAttempt.student_id == student.id,
                    QuizAttempt.submitted_at.is_not(None),
                )
            ):
                attempts[at.quiz_id].append(at)
        for q in quizzes:
            done = attempts.get(q.id, [])
            if q.closes_at >= now and not done:
                continue
            qz_due[q.group_id] += 1
            if not done:
                continue
            qz_done[q.group_id] += 1
            best = max(done, key=lambda x: x.score or 0)
            if best.max_score:
                percent = (best.score or 0) * 100 / best.max_score
                qz_scores[q.group_id].append(percent)
                if best.submitted_at and _month(best.submitted_at) >= start:
                    qz_month[_month(best.submitted_at)].append(percent)

    coins: dict[uuid.UUID | None, int] = {}
    if group_ids:
        coins = {
            gid: int(total)
            for gid, total in await session.execute(
                select(CoinTransaction.group_id, func.sum(CoinTransaction.amount))
                .where(
                    CoinTransaction.student_id == student.id,
                    CoinTransaction.group_id.in_(group_ids),
                    CoinTransaction.kind.in_([CoinKind.AWARD, CoinKind.REVOKE]),
                )
                .group_by(CoinTransaction.group_id)
            )
        }

    def attendance(counts: dict[str, int]) -> tuple[int, int]:
        attended = counts.get("present", 0) + counts.get("late", 0)
        return attended, attended + counts.get("absent", 0)

    groups = [
        GroupProgress(
            group_id=g.id,
            group_name=g.name,
            course_title=course,
            group_status=g.status,
            membership_status=m.status,
            attendance=ratio(*attendance(att_group.get(g.id, {}))),
            homework=ScoreSummary(
                due=hw_due.get(g.id, 0),
                done=hw_done.get(g.id, 0),
                graded=len(hw_scores.get(g.id, [])),
                average_percent=_avg(hw_scores.get(g.id, [])),
            ),
            quizzes=ScoreSummary(
                due=qz_due.get(g.id, 0),
                done=qz_done.get(g.id, 0),
                graded=len(qz_scores.get(g.id, [])),
                average_percent=_avg(qz_scores.get(g.id, [])),
            ),
            coins_earned=coins.get(g.id, 0),
        )
        for m, g, course in rows
    ]
    return StudentProgress(
        student=PersonBrief.model_validate(student),
        generated_at=now,
        groups=groups,
        months=[
            MonthProgress(
                month=p,
                attendance=ratio(*attendance(att_month.get(p, {}))).percent,
                homework=_avg(hw_month.get(p, [])),
                quizzes=_avg(qz_month.get(p, [])),
            )
            for p in periods
        ],
    )


async def progress_for(
    session: AsyncSession, student: User, group_id: uuid.UUID
) -> GroupProgress | None:
    """One student's totals in one group (used for certificate eligibility)."""
    result = await _build(session, student, Group.id == group_id, 1)
    return result.groups[0] if result.groups else None
