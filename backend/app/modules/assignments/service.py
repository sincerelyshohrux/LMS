"""Assignments, versioned submissions, grading and return for rework (SPEC: Assignments).

Staff reach assignments through their group, so the group's data scope applies and
out-of-scope objects answer 404. Students see assignments of groups where their membership
is active. Every submission is a new immutable version; only the latest one is graded.
"""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import diff, record_audit
from app.core.errors import BadRequest, Conflict, NotFound
from app.core.pagination import PageParams
from app.core.permissions import Principal
from app.core.scope import group_scope_condition
from app.modules.academics.groups import assert_student, get_group
from app.modules.academics.models import (
    OPEN_GROUP_STATUSES,
    CourseModule,
    Group,
    GroupStudent,
    Lesson,
    MembershipStatus,
)
from app.modules.academics.schemas import PersonBrief
from app.modules.assignments.models import (
    Assignment,
    AssignmentAttachment,
    Submission,
    SubmissionFile,
    SubmissionStatus,
    SubmissionType,
)
from app.modules.assignments.schemas import (
    AssignmentCreate,
    AssignmentOut,
    AssignmentUpdate,
    GradeIn,
    LessonRef,
    MyAssignmentDetail,
    MyAssignmentOut,
    PendingSubmission,
    ReturnIn,
    StudentSubmissionRow,
    SubmissionCreate,
    SubmissionOut,
)
from app.modules.media.models import MediaFile, MediaPurpose, MediaStatus
from app.modules.media.schemas import MediaOut
from app.modules.notifications.models import NotificationKind
from app.modules.notifications.service import notify
from app.modules.rewards import auto as auto_coins
from app.modules.rewards.models import CoinReason
from app.modules.users.models import User


def _now() -> datetime:
    return datetime.now(UTC)


def _not_found() -> NotFound:
    return NotFound("ASSIGNMENT_NOT_FOUND", "Assignment not found")


def _submission_not_found() -> NotFound:
    return NotFound("SUBMISSION_NOT_FOUND", "Submission not found")


def _latest_versions() -> Any:
    """Subquery: the latest version number per (assignment, student)."""
    return (
        select(
            Submission.assignment_id.label("assignment_id"),
            Submission.student_id.label("student_id"),
            func.max(Submission.version).label("version"),
        )
        .group_by(Submission.assignment_id, Submission.student_id)
        .subquery()
    )


def _latest_only[*Ts](stmt: Select[*Ts]) -> Select[*Ts]:
    latest = _latest_versions()
    joined = stmt.join(
        latest,
        and_(
            latest.c.assignment_id == Submission.assignment_id,
            latest.c.student_id == Submission.student_id,
            latest.c.version == Submission.version,
        ),
    )
    return joined


# ---------------------------------------------------------------------------
# Read models
# ---------------------------------------------------------------------------


async def _attachments(
    session: AsyncSession, assignment_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[MediaOut]]:
    out: dict[uuid.UUID, list[MediaOut]] = defaultdict(list)
    if not assignment_ids:
        return out
    rows = await session.execute(
        select(AssignmentAttachment.assignment_id, MediaFile)
        .join(MediaFile, MediaFile.id == AssignmentAttachment.media_id)
        .where(
            AssignmentAttachment.assignment_id.in_(assignment_ids),
            MediaFile.status == MediaStatus.READY,
        )
        .order_by(AssignmentAttachment.position)
    )
    for aid, media in rows.all():
        out[aid].append(MediaOut.model_validate(media))
    return out


async def _lesson_refs(
    session: AsyncSession, lesson_ids: Sequence[uuid.UUID | None]
) -> dict[uuid.UUID, LessonRef]:
    ids = [i for i in lesson_ids if i]
    if not ids:
        return {}
    rows = await session.execute(select(Lesson.id, Lesson.title).where(Lesson.id.in_(ids)))
    return {i: LessonRef(id=i, title=t) for i, t in rows.all()}


async def _assignment_outs(
    session: AsyncSession,
    assignments: Sequence[Assignment],
    *,
    counters: bool,
) -> list[AssignmentOut]:
    ids = [a.id for a in assignments]
    attachments = await _attachments(session, ids)
    lessons = await _lesson_refs(session, [a.lesson_id for a in assignments])
    group_ids = {a.group_id for a in assignments}
    names = dict(
        (await session.execute(select(Group.id, Group.name).where(Group.id.in_(group_ids)))).all()
    )
    totals: dict[uuid.UUID, int] = {}
    states: dict[tuple[uuid.UUID, str], int] = {}
    if counters and ids:
        totals = {
            gid: int(n)
            for gid, n in (
                await session.execute(
                    select(GroupStudent.group_id, func.count())
                    .where(
                        GroupStudent.group_id.in_(group_ids),
                        GroupStudent.status != MembershipStatus.LEFT,
                    )
                    .group_by(GroupStudent.group_id)
                )
            ).all()
        }
        rows = await session.execute(
            _latest_only(
                select(Submission.assignment_id, Submission.status, func.count())
                .where(Submission.assignment_id.in_(ids))
                .group_by(Submission.assignment_id, Submission.status)
            )
        )
        states = {(aid, status): int(n) for aid, status, n in rows.all()}
    return [
        AssignmentOut(
            id=a.id,
            group_id=a.group_id,
            group_name=names.get(a.group_id, ""),
            lesson=lessons.get(a.lesson_id) if a.lesson_id else None,
            title=a.title,
            description=a.description,
            deadline=a.deadline,
            max_score=a.max_score,
            submission_type=a.submission_type,
            allow_late=a.allow_late,
            created_at=a.created_at,
            attachments=attachments.get(a.id, []),
            students_total=totals.get(a.group_id, 0),
            submitted_count=states.get((a.id, SubmissionStatus.SUBMITTED), 0),
            graded_count=states.get((a.id, SubmissionStatus.GRADED), 0),
        )
        for a in assignments
    ]


async def _submission_outs(
    session: AsyncSession, submissions: Sequence[Submission]
) -> list[SubmissionOut]:
    if not submissions:
        return []
    files: dict[uuid.UUID, list[MediaOut]] = defaultdict(list)
    rows = await session.execute(
        select(SubmissionFile.submission_id, MediaFile)
        .join(MediaFile, MediaFile.id == SubmissionFile.media_id)
        .where(SubmissionFile.submission_id.in_([s.id for s in submissions]))
        .order_by(SubmissionFile.position)
    )
    for sid, media in rows.all():
        files[sid].append(MediaOut.model_validate(media))
    people_ids = {s.student_id for s in submissions} | {
        s.graded_by for s in submissions if s.graded_by
    }
    people = {
        uid: PersonBrief(id=uid, full_name=name)
        for uid, name in (
            await session.execute(select(User.id, User.full_name).where(User.id.in_(people_ids)))
        ).all()
    }
    return [
        SubmissionOut(
            id=s.id,
            assignment_id=s.assignment_id,
            student=people[s.student_id],
            version=s.version,
            text=s.text,
            link=s.link,
            files=files.get(s.id, []),
            submitted_at=s.submitted_at,
            is_late=s.is_late,
            status=s.status,
            score=s.score,
            feedback=s.feedback,
            graded_by=people.get(s.graded_by) if s.graded_by else None,
            graded_at=s.graded_at,
        )
        for s in submissions
    ]


# ---------------------------------------------------------------------------
# Staff: assignments
# ---------------------------------------------------------------------------


async def _staff_assignment(
    session: AsyncSession, principal: Principal, assignment_id: uuid.UUID, *, lock: bool = False
) -> tuple[Assignment, Group]:
    assignment = await session.get(Assignment, assignment_id, with_for_update=lock)
    if assignment is None:
        raise _not_found()
    try:
        group = await get_group(session, principal, assignment.group_id)
    except NotFound as exc:
        raise _not_found() from exc
    return assignment, group


def _audit(
    session: AsyncSession,
    principal: Principal,
    action: str,
    group: Group,
    entity_type: str,
    entity_id: uuid.UUID,
    changes: dict[str, Any],
) -> None:
    record_audit(
        session,
        actor_id=principal.id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        branch_id=group.branch_id,
        changes=changes,
    )


def _snapshot(a: Assignment) -> dict[str, Any]:
    return {
        "title": a.title,
        "lesson_id": str(a.lesson_id) if a.lesson_id else None,
        "deadline": a.deadline.isoformat(),
        "max_score": a.max_score,
        "submission_type": a.submission_type,
        "allow_late": a.allow_late,
    }


async def _assert_lesson_in_course(
    session: AsyncSession, group: Group, lesson_id: uuid.UUID
) -> None:
    found = await session.scalar(
        select(Lesson.id)
        .join(CourseModule, CourseModule.id == Lesson.module_id)
        .where(Lesson.id == lesson_id, CourseModule.course_id == group.course_id)
    )
    if found is None:
        raise BadRequest("LESSON_NOT_IN_COURSE", "The lesson does not belong to the group course")


async def _set_attachments(
    session: AsyncSession, assignment: Assignment, media_ids: list[uuid.UUID]
) -> None:
    if media_ids:
        found = set(
            await session.scalars(
                select(MediaFile.id).where(
                    MediaFile.id.in_(media_ids),
                    MediaFile.status == MediaStatus.READY,
                    MediaFile.purpose == MediaPurpose.ASSIGNMENT_ATTACHMENT,
                )
            )
        )
        if found != set(media_ids):
            raise BadRequest("ATTACHMENT_INVALID", "Attach only finished assignment files")
    existing = list(
        await session.scalars(
            select(AssignmentAttachment).where(AssignmentAttachment.assignment_id == assignment.id)
        )
    )
    for link in existing:
        await session.delete(link)
    await session.flush()
    for position, media_id in enumerate(media_ids, start=1):
        session.add(
            AssignmentAttachment(assignment_id=assignment.id, media_id=media_id, position=position)
        )


def _assert_open(group: Group) -> None:
    if group.status not in OPEN_GROUP_STATUSES:
        raise Conflict("GROUP_CLOSED", "The group is finished or archived")


async def list_group_assignments(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID
) -> list[AssignmentOut]:
    group = await get_group(session, principal, group_id)
    assignments = list(
        await session.scalars(
            select(Assignment)
            .where(Assignment.group_id == group.id)
            .order_by(Assignment.deadline.desc(), Assignment.created_at.desc())
        )
    )
    return await _assignment_outs(session, assignments, counters=True)


async def get_assignment(
    session: AsyncSession, principal: Principal, assignment_id: uuid.UUID
) -> AssignmentOut:
    assignment, _ = await _staff_assignment(session, principal, assignment_id)
    return (await _assignment_outs(session, [assignment], counters=True))[0]


async def create_assignment(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID, data: AssignmentCreate
) -> AssignmentOut:
    group = await get_group(session, principal, group_id)
    _assert_open(group)
    if data.deadline <= _now():
        raise BadRequest("DEADLINE_IN_PAST", "The deadline must be in the future")
    if data.lesson_id:
        await _assert_lesson_in_course(session, group, data.lesson_id)
    assignment = Assignment(
        group_id=group.id,
        lesson_id=data.lesson_id,
        title=data.title.strip(),
        description=data.description,
        deadline=data.deadline,
        max_score=data.max_score,
        submission_type=data.submission_type,
        allow_late=data.allow_late,
        created_by=principal.id,
    )
    session.add(assignment)
    await session.flush()
    await _set_attachments(session, assignment, data.attachment_ids)
    _audit(
        session,
        principal,
        "assignment.create",
        group,
        "assignment",
        assignment.id,
        {"group": group.name, **_snapshot(assignment)},
    )
    await session.commit()
    return await get_assignment(session, principal, assignment.id)


async def update_assignment(
    session: AsyncSession, principal: Principal, assignment_id: uuid.UUID, data: AssignmentUpdate
) -> AssignmentOut:
    assignment, group = await _staff_assignment(session, principal, assignment_id, lock=True)
    _assert_open(group)
    before = _snapshot(assignment)
    has_submissions = (
        await session.scalar(
            select(Submission.id).where(Submission.assignment_id == assignment.id).limit(1)
        )
        is not None
    )

    if data.title is not None:
        assignment.title = data.title.strip()
    if data.description is not None:
        assignment.description = data.description
    if data.clear_lesson:
        assignment.lesson_id = None
    elif data.lesson_id is not None:
        await _assert_lesson_in_course(session, group, data.lesson_id)
        assignment.lesson_id = data.lesson_id
    if data.deadline is not None:
        assignment.deadline = data.deadline
    if data.allow_late is not None:
        assignment.allow_late = data.allow_late
    if data.submission_type is not None and data.submission_type != assignment.submission_type:
        if has_submissions:
            raise Conflict("SUBMISSIONS_EXIST", "Students have already submitted")
        assignment.submission_type = data.submission_type
    if data.max_score is not None and data.max_score != assignment.max_score:
        top = await session.scalar(
            select(func.max(Submission.score)).where(Submission.assignment_id == assignment.id)
        )
        if top is not None and data.max_score < top:
            raise Conflict(
                "MAX_SCORE_BELOW_GRADES",
                "A given score is higher than the new maximum",
                details={"highest_score": top},
            )
        assignment.max_score = data.max_score
    if data.attachment_ids is not None:
        await _set_attachments(session, assignment, data.attachment_ids)

    changes = diff(before, _snapshot(assignment))
    if data.attachment_ids is not None:
        changes["attachments"] = len(data.attachment_ids)
    _audit(session, principal, "assignment.update", group, "assignment", assignment.id, changes)
    await session.commit()
    return await get_assignment(session, principal, assignment.id)


async def delete_assignment(
    session: AsyncSession, principal: Principal, assignment_id: uuid.UUID
) -> None:
    assignment, group = await _staff_assignment(session, principal, assignment_id, lock=True)
    if await session.scalar(
        select(Submission.id).where(Submission.assignment_id == assignment.id).limit(1)
    ):
        raise Conflict("SUBMISSIONS_EXIST", "Students have already submitted")
    _audit(
        session,
        principal,
        "assignment.delete",
        group,
        "assignment",
        assignment.id,
        {"title": assignment.title, "group": group.name},
    )
    await session.delete(assignment)
    await session.commit()


# ---------------------------------------------------------------------------
# Staff: submissions and grading
# ---------------------------------------------------------------------------


async def assignment_submissions(
    session: AsyncSession, principal: Principal, assignment_id: uuid.UUID
) -> list[StudentSubmissionRow]:
    assignment, group = await _staff_assignment(session, principal, assignment_id)
    members = dict(
        (
            await session.execute(
                select(GroupStudent.student_id, GroupStudent.status).where(
                    GroupStudent.group_id == group.id
                )
            )
        ).all()
    )
    versions = dict(
        (
            await session.execute(
                select(Submission.student_id, func.count())
                .where(Submission.assignment_id == assignment.id)
                .group_by(Submission.student_id)
            )
        ).all()
    )
    latest = list(
        await session.scalars(
            _latest_only(select(Submission).where(Submission.assignment_id == assignment.id))
        )
    )
    latest_out = {s.student.id: s for s in await _submission_outs(session, latest)}
    # Current members, plus former members who already submitted something.
    student_ids = {sid for sid, st in members.items() if st != MembershipStatus.LEFT} | set(
        versions
    )
    names = dict(
        (
            await session.execute(select(User.id, User.full_name).where(User.id.in_(student_ids)))
        ).all()
    )
    rows = [
        StudentSubmissionRow(
            student=PersonBrief(id=sid, full_name=names.get(sid, "")),
            membership_status=members.get(sid, MembershipStatus.LEFT),
            state=latest_out[sid].status if sid in latest_out else "not_submitted",
            versions=int(versions.get(sid, 0)),
            latest=latest_out.get(sid),
        )
        for sid in student_ids
    ]
    return sorted(rows, key=lambda r: r.student.full_name.lower())


async def student_history(
    session: AsyncSession, principal: Principal, assignment_id: uuid.UUID, student_id: uuid.UUID
) -> list[SubmissionOut]:
    assignment, _ = await _staff_assignment(session, principal, assignment_id)
    subs = list(
        await session.scalars(
            select(Submission)
            .where(Submission.assignment_id == assignment.id, Submission.student_id == student_id)
            .order_by(Submission.version.desc())
        )
    )
    return await _submission_outs(session, subs)


async def pending_queue(
    session: AsyncSession,
    principal: Principal,
    params: PageParams,
    group_id: uuid.UUID | None,
) -> tuple[list[PendingSubmission], int]:
    stmt = (
        _latest_only(select(Submission, Assignment, Group))
        .join(Assignment, Assignment.id == Submission.assignment_id)
        .join(Group, Group.id == Assignment.group_id)
        .where(Submission.status == SubmissionStatus.SUBMITTED, group_scope_condition(principal))
    )
    if group_id:
        stmt = stmt.where(Group.id == group_id)
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = (
        await session.execute(
            stmt.order_by(Submission.submitted_at, Submission.id)
            .offset(params.offset)
            .limit(params.limit)
        )
    ).all()
    outs = await _submission_outs(session, [s for s, _, _ in rows])
    return [
        PendingSubmission(
            submission=out,
            assignment=LessonRef(id=a.id, title=a.title),
            group=LessonRef(id=g.id, title=g.name),
            max_score=a.max_score,
        )
        for out, (_, a, g) in zip(outs, rows, strict=True)
    ], total


async def _reviewable(
    session: AsyncSession, principal: Principal, submission_id: uuid.UUID
) -> tuple[Submission, Assignment, Group]:
    submission = await session.get(Submission, submission_id, with_for_update=True)
    if submission is None:
        raise _submission_not_found()
    try:
        assignment, group = await _staff_assignment(session, principal, submission.assignment_id)
    except NotFound as exc:
        raise _submission_not_found() from exc
    newest = await session.scalar(
        select(func.max(Submission.version)).where(
            Submission.assignment_id == submission.assignment_id,
            Submission.student_id == submission.student_id,
        )
    )
    if newest != submission.version:
        raise Conflict("NOT_LATEST_VERSION", "Only the latest version can be reviewed")
    return submission, assignment, group


async def grade_submission(
    session: AsyncSession, principal: Principal, submission_id: uuid.UUID, data: GradeIn
) -> SubmissionOut:
    submission, assignment, group = await _reviewable(session, principal, submission_id)
    if submission.status == SubmissionStatus.RETURNED:
        raise Conflict("SUBMISSION_RETURNED", "Returned work waits for a new version")
    if data.score > assignment.max_score:
        raise BadRequest(
            "SCORE_TOO_HIGH",
            "The score is higher than the maximum",
            details={"max_score": assignment.max_score},
        )
    before = {"status": submission.status, "score": submission.score}
    submission.status = SubmissionStatus.GRADED
    submission.score = data.score
    submission.feedback = data.feedback.strip() if data.feedback and data.feedback.strip() else None
    submission.graded_by = principal.id
    submission.graded_at = _now()
    _audit(
        session,
        principal,
        "submission.grade",
        group,
        "submission",
        submission.id,
        {
            "assignment": assignment.title,
            "student_id": str(submission.student_id),
            "version": submission.version,
            **diff(before, {"status": submission.status, "score": submission.score}),
        },
    )
    notify(
        session,
        [submission.student_id],
        NotificationKind.SUBMISSION_GRADED,
        {"assignment": assignment.title, "score": data.score, "max_score": assignment.max_score},
        f"/cabinet/assignments/{assignment.id}",
    )
    rules = await auto_coins.active_rules(session, group)
    if rules is not None and rules.homework:
        await auto_coins.sync(
            session,
            group=group,
            student_id=submission.student_id,
            source=f"hw:{assignment.id}:{submission.student_id}",
            reason=CoinReason.HOMEWORK,
            amount=rules.homework,
            earned=auto_coins.reached(data.score, assignment.max_score, rules.homework_percent),
            note=assignment.title,
        )
    await session.commit()
    return (await _submission_outs(session, [submission]))[0]


async def return_submission(
    session: AsyncSession, principal: Principal, submission_id: uuid.UUID, data: ReturnIn
) -> SubmissionOut:
    submission, assignment, group = await _reviewable(session, principal, submission_id)
    if submission.status == SubmissionStatus.GRADED:
        raise Conflict("ALREADY_GRADED", "Graded work cannot be returned")
    if submission.status == SubmissionStatus.RETURNED:
        raise Conflict("SUBMISSION_RETURNED", "Already returned")
    submission.status = SubmissionStatus.RETURNED
    submission.feedback = data.feedback
    submission.graded_by = principal.id
    _audit(
        session,
        principal,
        "submission.return",
        group,
        "submission",
        submission.id,
        {
            "assignment": assignment.title,
            "student_id": str(submission.student_id),
            "version": submission.version,
        },
    )
    notify(
        session,
        [submission.student_id],
        NotificationKind.SUBMISSION_RETURNED,
        {"assignment": assignment.title},
        f"/cabinet/assignments/{assignment.id}",
    )
    await session.commit()
    return (await _submission_outs(session, [submission]))[0]


# ---------------------------------------------------------------------------
# Student cabinet
# ---------------------------------------------------------------------------


def _block_reason(
    assignment: Assignment, group: Group, latest: Submission | None, now: datetime
) -> str | None:
    """Why the student cannot submit (a new version) right now, or None."""
    if group.status not in OPEN_GROUP_STATUSES:
        return "GROUP_CLOSED"
    if latest is not None and latest.status == SubmissionStatus.GRADED:
        return "ALREADY_GRADED"
    if latest is not None and latest.status == SubmissionStatus.RETURNED:
        return None  # rework the teacher asked for is always accepted
    if now > assignment.deadline and not assignment.allow_late:
        return "DEADLINE_PASSED"
    return None


def _my_assignments_stmt(student_id: uuid.UUID) -> Select[Assignment, Group]:
    return (
        select(Assignment, Group)
        .join(Group, Group.id == Assignment.group_id)
        .join(GroupStudent, GroupStudent.group_id == Group.id)
        .where(
            GroupStudent.student_id == student_id,
            GroupStudent.status == MembershipStatus.ACTIVE,
        )
    )


async def _my_latest(
    session: AsyncSession, student_id: uuid.UUID, assignment_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, Submission]:
    if not assignment_ids:
        return {}
    rows = await session.scalars(
        _latest_only(
            select(Submission).where(
                Submission.student_id == student_id,
                Submission.assignment_id.in_(assignment_ids),
            )
        )
    )
    return {s.assignment_id: s for s in rows}


def _my_out(
    base: AssignmentOut, assignment: Assignment, group: Group, latest: Submission | None
) -> dict[str, Any]:
    reason = _block_reason(assignment, group, latest, _now())
    return {
        **base.model_dump(exclude={"students_total", "submitted_count", "graded_count"}),
        "state": latest.status if latest else "not_submitted",
        "score": latest.score if latest else None,
        "can_submit": reason is None,
        "blocked_reason": reason,
    }


async def my_assignments(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID | None
) -> list[MyAssignmentOut]:
    student = assert_student(principal)
    stmt = _my_assignments_stmt(student.id)
    if group_id:
        stmt = stmt.where(Group.id == group_id)
    rows = (await session.execute(stmt.order_by(Assignment.deadline))).all()
    outs = await _assignment_outs(session, [a for a, _ in rows], counters=False)
    latest = await _my_latest(session, student.id, [a.id for a, _ in rows])
    return [
        MyAssignmentOut(**_my_out(out, a, g, latest.get(a.id)))
        for out, (a, g) in zip(outs, rows, strict=True)
    ]


async def _my_assignment(
    session: AsyncSession, student: User, assignment_id: uuid.UUID
) -> tuple[Assignment, Group]:
    row = (
        await session.execute(
            _my_assignments_stmt(student.id).where(Assignment.id == assignment_id)
        )
    ).first()
    if row is None:
        raise _not_found()
    return row[0], row[1]


async def my_assignment(
    session: AsyncSession, principal: Principal, assignment_id: uuid.UUID
) -> MyAssignmentDetail:
    student = assert_student(principal)
    assignment, group = await _my_assignment(session, student, assignment_id)
    out = (await _assignment_outs(session, [assignment], counters=False))[0]
    subs = list(
        await session.scalars(
            select(Submission)
            .where(Submission.assignment_id == assignment.id, Submission.student_id == student.id)
            .order_by(Submission.version.desc())
        )
    )
    return MyAssignmentDetail(
        **_my_out(out, assignment, group, subs[0] if subs else None),
        submissions=await _submission_outs(session, subs),
    )


async def submit(
    session: AsyncSession, principal: Principal, assignment_id: uuid.UUID, data: SubmissionCreate
) -> MyAssignmentDetail:
    student = assert_student(principal)
    assignment, group = await _my_assignment(session, student, assignment_id)
    latest_rows = await _my_latest(session, student.id, [assignment.id])
    latest = latest_rows.get(assignment.id)
    now = _now()
    reason = _block_reason(assignment, group, latest, now)
    if reason:
        raise Conflict(reason, "Submitting is closed for this assignment")

    match assignment.submission_type:
        case SubmissionType.FILE:
            if not data.file_ids:
                raise BadRequest("FILES_REQUIRED", "Attach at least one file")
        case SubmissionType.TEXT:
            if not data.text:
                raise BadRequest("TEXT_REQUIRED", "Write an answer")
        case SubmissionType.LINK:
            if not data.link:
                raise BadRequest("LINK_REQUIRED", "Add a link")
    if data.file_ids and assignment.submission_type != SubmissionType.FILE:
        raise BadRequest("FILES_NOT_ALLOWED", "This assignment does not take files")
    if data.file_ids:
        owned = set(
            await session.scalars(
                select(MediaFile.id).where(
                    MediaFile.id.in_(data.file_ids),
                    MediaFile.uploaded_by == student.id,
                    MediaFile.status == MediaStatus.READY,
                    MediaFile.purpose == MediaPurpose.SUBMISSION_FILE,
                )
            )
        )
        if owned != set(data.file_ids):
            raise BadRequest("FILE_INVALID", "Attach only your own finished uploads")

    submission = Submission(
        assignment_id=assignment.id,
        student_id=student.id,
        version=(latest.version if latest else 0) + 1,
        text=data.text,
        link=data.link if assignment.submission_type == SubmissionType.LINK else None,
        submitted_at=now,
        is_late=now > assignment.deadline,
        status=SubmissionStatus.SUBMITTED,
    )
    session.add(submission)
    try:
        await session.flush()
    except IntegrityError as exc:  # two tabs submitting at once
        await session.rollback()
        raise Conflict("SUBMISSION_CONFLICT", "Another version was just submitted") from exc
    for position, media_id in enumerate(data.file_ids, start=1):
        session.add(
            SubmissionFile(submission_id=submission.id, media_id=media_id, position=position)
        )
    record_audit(
        session,
        actor_id=student.id,
        action="submission.create",
        entity_type="submission",
        entity_id=submission.id,
        branch_id=group.branch_id,
        changes={
            "assignment": assignment.title,
            "version": submission.version,
            "is_late": submission.is_late,
            "files": len(data.file_ids),
        },
    )
    notify(
        session,
        [group.teacher_id],
        NotificationKind.SUBMISSION_NEW,
        {"student": student.full_name, "assignment": assignment.title},
        f"/assignments/{assignment.id}",
    )
    await session.commit()
    return await my_assignment(session, principal, assignment.id)
