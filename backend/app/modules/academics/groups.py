"""Groups, membership, lesson releases, progress and the student cabinet.

Visibility follows the data scope: center-wide users see every group, branch users their
branch, teachers (own_groups) the groups they teach. Out-of-scope groups are reported as 404.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import diff, record_audit
from app.core.errors import BadRequest, Conflict, Forbidden, NotFound
from app.core.pagination import PageParams
from app.core.permissions import Principal
from app.core.scope import can_access_group, group_scope_condition, resolve_branch_for_create
from app.modules.academics.courses import escape_like
from app.modules.academics.models import (
    OPEN_GROUP_STATUSES,
    Course,
    CourseModule,
    Group,
    GroupStudent,
    Lesson,
    LessonProgress,
    LessonRelease,
    MembershipStatus,
)
from app.modules.academics.schedule import schedule_to_json, sessions_held
from app.modules.academics.schemas import (
    CourseBrief,
    GroupCreate,
    GroupLessonOut,
    GroupOut,
    GroupProgress,
    GroupUpdate,
    MemberOut,
    MyGroupOut,
    MyLessonBrief,
    MyLessonOut,
    PersonBrief,
    ScheduleSlot,
    StudentProgress,
)
from app.modules.access.models import UserType
from app.modules.branches.models import Branch
from app.modules.notifications.models import NotificationKind
from app.modules.notifications.service import active_student_ids, notify
from app.modules.users.models import User


def _snapshot(g: Group) -> dict[str, Any]:
    return {
        "name": g.name,
        "teacher_id": str(g.teacher_id),
        "schedule": g.schedule,
        "start_date": g.start_date.isoformat(),
        "end_date": g.end_date.isoformat() if g.end_date else None,
        "status": g.status,
        "monthly_fee": g.monthly_fee,
        "room": g.room,
    }


def _audit(
    session: AsyncSession,
    principal: Principal,
    action: str,
    group: Group,
    changes: dict[str, Any],
    entity_type: str = "group",
    entity_id: uuid.UUID | None = None,
) -> None:
    record_audit(
        session,
        actor_id=principal.id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id or group.id,
        branch_id=group.branch_id,
        changes=changes,
    )


# ---------------------------------------------------------------------------
# Read models
# ---------------------------------------------------------------------------


async def _lessons_per_course(
    session: AsyncSession, course_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, int]:
    rows = await session.execute(
        select(CourseModule.course_id, func.count(Lesson.id))
        .join(Lesson, Lesson.module_id == CourseModule.id)
        .where(CourseModule.course_id.in_(course_ids))
        .group_by(CourseModule.course_id)
    )
    return {cid: int(n) for cid, n in rows.all()}


async def _group_outs(session: AsyncSession, groups: Sequence[Group]) -> list[GroupOut]:
    if not groups:
        return []
    ids = [g.id for g in groups]
    courses = {
        c.id: c
        for c in await session.scalars(
            select(Course).where(Course.id.in_({g.course_id for g in groups}))
        )
    }
    teachers = {
        u.id: u
        for u in await session.scalars(
            select(User).where(User.id.in_({g.teacher_id for g in groups}))
        )
    }
    members = dict(
        (
            await session.execute(
                select(GroupStudent.group_id, func.count())
                .where(GroupStudent.group_id.in_(ids), GroupStudent.status != MembershipStatus.LEFT)
                .group_by(GroupStudent.group_id)
            )
        ).all()
    )
    releases = dict(
        (
            await session.execute(
                select(LessonRelease.group_id, func.count())
                .where(LessonRelease.group_id.in_(ids))
                .group_by(LessonRelease.group_id)
            )
        ).all()
    )
    totals = await _lessons_per_course(session, list(courses))
    return [
        GroupOut(
            id=g.id,
            name=g.name,
            branch_id=g.branch_id,
            course=CourseBrief.model_validate(courses[g.course_id]),
            teacher=PersonBrief.model_validate(teachers[g.teacher_id]),
            schedule=[ScheduleSlot.model_validate(s) for s in g.schedule],
            start_date=g.start_date,
            end_date=g.end_date,
            status=g.status,
            monthly_fee=g.monthly_fee,
            room=g.room,
            students_count=int(members.get(g.id, 0)),
            released_count=int(releases.get(g.id, 0)),
            lessons_total=totals.get(g.course_id, 0),
            created_at=g.created_at,
        )
        for g in groups
    ]


async def group_out(session: AsyncSession, group: Group) -> GroupOut:
    return (await _group_outs(session, [group]))[0]


async def list_groups(
    session: AsyncSession,
    principal: Principal,
    params: PageParams,
    *,
    search: str | None = None,
    status: str | None = None,
    course_id: uuid.UUID | None = None,
    teacher_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
) -> tuple[list[GroupOut], int]:
    stmt: Select[Group] = select(Group).where(group_scope_condition(principal))
    if search:
        stmt = stmt.where(Group.name.ilike(escape_like(search), escape="\\"))
    if status:
        stmt = stmt.where(Group.status == status)
    if course_id:
        stmt = stmt.where(Group.course_id == course_id)
    if teacher_id:
        stmt = stmt.where(Group.teacher_id == teacher_id)
    if branch_id:
        stmt = stmt.where(Group.branch_id == branch_id)
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    groups = list(
        await session.scalars(
            stmt.order_by(Group.start_date.desc(), Group.name, Group.id)
            .limit(params.limit)
            .offset(params.offset)
        )
    )
    return await _group_outs(session, groups), total


async def get_group(session: AsyncSession, principal: Principal, group_id: uuid.UUID) -> Group:
    group = await session.get(Group, group_id)
    if group is None or not can_access_group(principal, group):
        raise NotFound("GROUP_NOT_FOUND", "Group not found")
    return group


# ---------------------------------------------------------------------------
# Create / update
# ---------------------------------------------------------------------------


async def _assert_teacher(
    session: AsyncSession, teacher_id: uuid.UUID, branch_id: uuid.UUID
) -> None:
    teacher = await session.get(User, teacher_id)
    if (
        teacher is None
        or teacher.user_type != UserType.STAFF
        or not teacher.is_active
        or teacher.branch_id != branch_id
    ):
        raise BadRequest(
            "TEACHER_INVALID", "Teacher must be an active staff member of the group's branch"
        )


async def _assert_name_free(
    session: AsyncSession, branch_id: uuid.UUID, name: str, exclude: uuid.UUID | None = None
) -> None:
    stmt = select(Group.id).where(
        Group.branch_id == branch_id, func.lower(Group.name) == name.lower()
    )
    if exclude is not None:
        stmt = stmt.where(Group.id != exclude)
    if await session.scalar(stmt):
        raise Conflict("GROUP_NAME_TAKEN", "A group with this name already exists in the branch")


async def create_group(session: AsyncSession, principal: Principal, data: GroupCreate) -> GroupOut:
    branch_id = resolve_branch_for_create(principal, data.branch_id)
    branch = await session.get(Branch, branch_id)
    if branch is None or not branch.is_active:
        raise BadRequest("BRANCH_NOT_FOUND", "Branch not found or inactive")
    course = await session.get(Course, data.course_id)
    if course is None or not course.is_active:
        raise BadRequest("COURSE_NOT_FOUND", "Course not found or inactive")
    await _assert_teacher(session, data.teacher_id, branch_id)
    await _assert_name_free(session, branch_id, data.name)

    group = Group(
        name=data.name.strip(),
        course_id=course.id,
        teacher_id=data.teacher_id,
        branch_id=branch_id,
        schedule=schedule_to_json(data.schedule),
        start_date=data.start_date,
        end_date=data.end_date,
        monthly_fee=data.monthly_fee,
        room=data.room,
        created_by=principal.id,
    )
    session.add(group)
    await session.flush()
    _audit(
        session,
        principal,
        "group.create",
        group,
        {"after": {**_snapshot(group), "course_id": str(course.id)}},
    )
    await _commit_group(session)
    return await group_out(session, group)


async def _commit_group(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if "uq_groups_branch_id_name" in str(exc.orig):
            raise Conflict("GROUP_NAME_TAKEN", "A group with this name already exists") from exc
        raise


async def update_group(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID, data: GroupUpdate
) -> GroupOut:
    group = await get_group(session, principal, group_id)
    before = _snapshot(group)
    fields = data.model_fields_set
    if data.name is not None and data.name.strip() != group.name:
        await _assert_name_free(session, group.branch_id, data.name.strip(), exclude=group.id)
        group.name = data.name.strip()
    if data.teacher_id is not None and data.teacher_id != group.teacher_id:
        await _assert_teacher(session, data.teacher_id, group.branch_id)
        group.teacher_id = data.teacher_id
    if data.schedule is not None:
        group.schedule = schedule_to_json(data.schedule)
    if data.start_date is not None:
        group.start_date = data.start_date
    if "end_date" in fields:
        group.end_date = data.end_date
    if group.end_date is not None and group.end_date < group.start_date:
        raise BadRequest("INVALID_DATES", "end_date must not be before start_date")
    if data.status is not None:
        group.status = data.status
    if data.monthly_fee is not None:
        group.monthly_fee = data.monthly_fee
    if "room" in fields:
        group.room = data.room

    changes = diff(before, _snapshot(group))
    if changes["after"]:
        _audit(session, principal, "group.update", group, changes)
    await _commit_group(session)
    return await group_out(session, group)


# ---------------------------------------------------------------------------
# Membership
# ---------------------------------------------------------------------------


def _member_out(m: GroupStudent, student: User) -> MemberOut:
    return MemberOut(
        id=m.id,
        student=PersonBrief.model_validate(student),
        status=m.status,
        joined_at=m.joined_at,
        left_at=m.left_at,
    )


async def list_members(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID, include_left: bool
) -> list[MemberOut]:
    group = await get_group(session, principal, group_id)
    stmt = (
        select(GroupStudent, User)
        .join(User, User.id == GroupStudent.student_id)
        .where(GroupStudent.group_id == group.id)
    )
    if not include_left:
        stmt = stmt.where(GroupStudent.status != MembershipStatus.LEFT)
    rows = await session.execute(stmt.order_by(User.full_name, GroupStudent.joined_at))
    return [_member_out(m, u) for m, u in rows.all()]


async def add_member(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID, student_id: uuid.UUID
) -> MemberOut:
    group = await get_group(session, principal, group_id)
    if group.status not in OPEN_GROUP_STATUSES:
        raise Conflict("GROUP_CLOSED", "Members cannot be added to a finished or archived group")
    student = await session.get(User, student_id)
    if student is None or not student.is_student or not student.is_active:
        raise BadRequest("STUDENT_NOT_FOUND", "Student not found or inactive")
    if student.branch_id != group.branch_id:
        raise BadRequest("STUDENT_OTHER_BRANCH", "A student can only join a group of their branch")
    current = await session.scalar(
        select(GroupStudent.id).where(
            GroupStudent.group_id == group.id,
            GroupStudent.student_id == student.id,
            GroupStudent.status != MembershipStatus.LEFT,
        )
    )
    if current:
        raise Conflict("ALREADY_MEMBER", "The student is already in this group")

    member = GroupStudent(group_id=group.id, student_id=student.id, created_by=principal.id)
    session.add(member)
    await session.flush()
    _audit(
        session,
        principal,
        "group.member_add",
        group,
        {"after": {"group_id": str(group.id), "student_id": str(student.id)}},
        entity_type="user",
        entity_id=student.id,
    )
    try:
        await session.commit()
    except IntegrityError as exc:  # concurrent add of the same student
        await session.rollback()
        raise Conflict("ALREADY_MEMBER", "The student is already in this group") from exc
    await session.refresh(member)
    return _member_out(member, student)


async def update_member(
    session: AsyncSession,
    principal: Principal,
    group_id: uuid.UUID,
    member_id: uuid.UUID,
    status: str,
) -> MemberOut:
    group = await get_group(session, principal, group_id)
    member = await session.get(GroupStudent, member_id)
    if member is None or member.group_id != group.id:
        raise NotFound("MEMBER_NOT_FOUND", "Membership not found")
    if member.status == MembershipStatus.LEFT:
        raise Conflict("MEMBERSHIP_ENDED", "Add the student again to rejoin")
    student = await session.get(User, member.student_id)
    if student is None:  # pragma: no cover - FK guarantees it
        raise NotFound("STUDENT_NOT_FOUND", "Student not found")
    if member.status != status:
        before = member.status
        member.status = status
        if status == MembershipStatus.LEFT:
            member.left_at = datetime.now(UTC)
        _audit(
            session,
            principal,
            "group.member_status",
            group,
            {"before": {"status": before}, "after": {"status": status, "group_id": str(group.id)}},
            entity_type="user",
            entity_id=student.id,
        )
        await session.commit()
        await session.refresh(member)
    return _member_out(member, student)


# ---------------------------------------------------------------------------
# Lesson releases
# ---------------------------------------------------------------------------


def _course_lessons(course_id: uuid.UUID) -> Select[Lesson, CourseModule]:
    return (
        select(Lesson, CourseModule)
        .join(CourseModule, CourseModule.id == Lesson.module_id)
        .where(CourseModule.course_id == course_id)
        .order_by(CourseModule.position, Lesson.position)
    )


async def group_lessons(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID
) -> list[GroupLessonOut]:
    group = await get_group(session, principal, group_id)
    released = dict(
        (
            await session.execute(
                select(LessonRelease.lesson_id, LessonRelease.released_at).where(
                    LessonRelease.group_id == group.id
                )
            )
        ).all()
    )
    rows = await session.execute(_course_lessons(group.course_id))
    return [
        GroupLessonOut(
            id=lesson.id,
            module_id=module.id,
            module_title=module.title,
            title=lesson.title,
            released_at=released.get(lesson.id),
        )
        for lesson, module in rows.all()
    ]


async def release_lesson(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID, lesson_id: uuid.UUID
) -> list[GroupLessonOut]:
    group = await get_group(session, principal, group_id)
    if group.status not in OPEN_GROUP_STATUSES:
        raise Conflict("GROUP_CLOSED", "Lessons cannot be released to a finished or archived group")
    lesson = await session.get(Lesson, lesson_id)
    module = await session.get(CourseModule, lesson.module_id) if lesson else None
    if lesson is None or module is None or module.course_id != group.course_id:
        raise BadRequest("LESSON_NOT_IN_COURSE", "The lesson does not belong to the group's course")
    exists = await session.scalar(
        select(LessonRelease.id).where(
            LessonRelease.group_id == group.id, LessonRelease.lesson_id == lesson.id
        )
    )
    if exists:
        raise Conflict("ALREADY_RELEASED", "The lesson is already released to this group")
    session.add(LessonRelease(group_id=group.id, lesson_id=lesson.id, released_by=principal.id))
    _audit(
        session,
        principal,
        "lesson.release",
        group,
        {"after": {"lesson_id": str(lesson.id), "title": lesson.title}},
    )
    notify(
        session,
        await active_student_ids(session, group.id),
        NotificationKind.LESSON_RELEASED,
        {"lesson": lesson.title, "group": group.name},
        f"/cabinet/lessons/{lesson.id}",
    )
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise Conflict("ALREADY_RELEASED", "The lesson is already released to this group") from exc
    return await group_lessons(session, principal, group.id)


# ---------------------------------------------------------------------------
# Progress
# ---------------------------------------------------------------------------


async def group_progress(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID
) -> GroupProgress:
    group = await get_group(session, principal, group_id)
    released_ids = select(LessonRelease.lesson_id).where(LessonRelease.group_id == group.id)
    released = int(
        await session.scalar(select(func.count()).select_from(released_ids.subquery())) or 0
    )
    total = (await _lessons_per_course(session, [group.course_id])).get(group.course_id, 0)
    held = sessions_held(group.schedule, group.start_date, group.end_date)

    rows = await session.execute(
        select(GroupStudent, User)
        .join(User, User.id == GroupStudent.student_id)
        .where(GroupStudent.group_id == group.id, GroupStudent.status != MembershipStatus.LEFT)
        .order_by(User.full_name)
    )
    members = list(rows.all())
    completed = dict(
        (
            await session.execute(
                select(LessonProgress.student_id, func.count())
                .where(
                    LessonProgress.student_id.in_([u.id for _, u in members]),
                    LessonProgress.lesson_id.in_(released_ids),
                )
                .group_by(LessonProgress.student_id)
            )
        ).all()
    )
    students = [
        StudentProgress(
            student=PersonBrief.model_validate(u),
            status=m.status,
            completed=int(completed.get(u.id, 0)),
            percent=round(100 * int(completed.get(u.id, 0)) / released) if released else 0,
        )
        for m, u in members
    ]
    return GroupProgress(
        released=released, lessons_total=total, expected=min(held, total), students=students
    )


# ---------------------------------------------------------------------------
# Student cabinet. Students see released lessons only while their membership is active.
# ---------------------------------------------------------------------------


def assert_student(principal: Principal) -> User:
    if not principal.user.is_student:
        raise Forbidden("STUDENT_ONLY", "Only students use the cabinet endpoints")
    return principal.user


def _active_group_ids(student_id: uuid.UUID) -> Select[uuid.UUID]:
    return select(GroupStudent.group_id).where(
        GroupStudent.student_id == student_id, GroupStudent.status == MembershipStatus.ACTIVE
    )


async def my_groups(session: AsyncSession, principal: Principal) -> list[MyGroupOut]:
    student = assert_student(principal)
    rows = list(
        (
            await session.execute(
                select(GroupStudent, Group)
                .join(Group, Group.id == GroupStudent.group_id)
                .where(
                    GroupStudent.student_id == student.id,
                    GroupStudent.status != MembershipStatus.LEFT,
                )
                .order_by(Group.start_date.desc())
            )
        ).all()
    )
    outs = {o.id: o for o in await _group_outs(session, [g for _, g in rows])}
    done = dict(
        (
            await session.execute(
                select(LessonRelease.group_id, func.count())
                .join(
                    LessonProgress,
                    (LessonProgress.lesson_id == LessonRelease.lesson_id)
                    & (LessonProgress.student_id == student.id),
                )
                .where(LessonRelease.group_id.in_([g.id for _, g in rows]))
                .group_by(LessonRelease.group_id)
            )
        ).all()
    )
    return [
        MyGroupOut(
            id=g.id,
            name=g.name,
            course=outs[g.id].course,
            teacher=outs[g.id].teacher,
            schedule=outs[g.id].schedule,
            room=g.room,
            group_status=g.status,
            membership_status=m.status,
            released=outs[g.id].released_count,
            completed=int(done.get(g.id, 0)),
        )
        for m, g in rows
    ]


async def my_group_lessons(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID
) -> list[MyLessonBrief]:
    student = assert_student(principal)
    active = await session.scalar(
        _active_group_ids(student.id).where(GroupStudent.group_id == group_id)
    )
    if not active:
        raise NotFound("GROUP_NOT_FOUND", "Group not found")
    rows = await session.execute(
        select(Lesson, CourseModule, LessonRelease.released_at, LessonProgress.id)
        .join(CourseModule, CourseModule.id == Lesson.module_id)
        .join(
            LessonRelease,
            (LessonRelease.lesson_id == Lesson.id) & (LessonRelease.group_id == group_id),
        )
        .outerjoin(
            LessonProgress,
            (LessonProgress.lesson_id == Lesson.id) & (LessonProgress.student_id == student.id),
        )
        .order_by(CourseModule.position, Lesson.position)
    )
    return [
        MyLessonBrief(
            id=lesson.id,
            module_title=module.title,
            title=lesson.title,
            released_at=released_at,
            completed=progress_id is not None,
        )
        for lesson, module, released_at, progress_id in rows.all()
    ]


async def _visible_lesson(session: AsyncSession, student: User, lesson_id: uuid.UUID) -> Lesson:
    visible = await session.scalar(
        select(LessonRelease.id)
        .where(
            LessonRelease.lesson_id == lesson_id,
            LessonRelease.group_id.in_(_active_group_ids(student.id)),
        )
        .limit(1)
    )
    lesson = await session.get(Lesson, lesson_id) if visible else None
    if lesson is None:
        raise NotFound("LESSON_NOT_FOUND", "Lesson not found")
    return lesson


async def my_lesson(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID
) -> MyLessonOut:
    student = assert_student(principal)
    lesson = await _visible_lesson(session, student, lesson_id)
    module = await session.get(CourseModule, lesson.module_id)
    done = await session.scalar(
        select(LessonProgress.id).where(
            LessonProgress.lesson_id == lesson.id, LessonProgress.student_id == student.id
        )
    )
    return MyLessonOut(
        id=lesson.id,
        module_title=module.title if module else "",
        title=lesson.title,
        content=lesson.content,
        completed=done is not None,
    )


async def complete_lesson(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID
) -> MyLessonOut:
    student = assert_student(principal)
    lesson = await _visible_lesson(session, student, lesson_id)
    exists = await session.scalar(
        select(LessonProgress.id).where(
            LessonProgress.lesson_id == lesson.id, LessonProgress.student_id == student.id
        )
    )
    if not exists:
        session.add(LessonProgress(student_id=student.id, lesson_id=lesson.id))
        try:
            await session.commit()
        except IntegrityError:  # double click: already recorded
            await session.rollback()
    return await my_lesson(session, principal, lesson.id)
