"""Course content: courses, modules and lessons.

Courses are global. Anyone with course.manage creates/edits courses; anyone with
lesson.manage edits modules and lessons of any course (SPEC FIX-22). Every edit is audited.
"""

import uuid
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import diff, record_audit
from app.core.errors import BadRequest, Conflict, NotFound
from app.core.pagination import PageParams
from app.core.permissions import Principal
from app.modules.academics.models import Course, CourseModule, Group, Lesson, LessonRelease
from app.modules.academics.schemas import (
    CourseCreate,
    CourseDetail,
    CourseOut,
    CourseUpdate,
    LessonCreate,
    LessonUpdate,
    ModuleCreate,
    ModuleOut,
    ModuleUpdate,
    ReorderIn,
)


def escape_like(value: str) -> str:
    escaped = value.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _course_snapshot(c: Course) -> dict[str, Any]:
    return {
        "title": c.title,
        "description": c.description,
        "duration_months": c.duration_months,
        "is_active": c.is_active,
    }


def _audit(
    session: AsyncSession,
    principal: Principal,
    action: str,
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
        changes=changes,
    )


# ---------------------------------------------------------------------------
# Courses
# ---------------------------------------------------------------------------


def _counts() -> tuple[Any, Any, Any]:
    modules = (
        select(func.count(CourseModule.id))
        .where(CourseModule.course_id == Course.id)
        .scalar_subquery()
    )
    lessons = (
        select(func.count(Lesson.id))
        .join(CourseModule, CourseModule.id == Lesson.module_id)
        .where(CourseModule.course_id == Course.id)
        .scalar_subquery()
    )
    groups = select(func.count(Group.id)).where(Group.course_id == Course.id).scalar_subquery()
    return modules, lessons, groups


def _course_out(course: Course, modules: int, lessons: int, groups: int) -> CourseOut:
    out = CourseOut.model_validate(course)
    out.modules_count, out.lessons_count, out.groups_count = modules, lessons, groups
    return out


async def list_courses(
    session: AsyncSession,
    params: PageParams,
    search: str | None = None,
    is_active: bool | None = None,
) -> tuple[list[CourseOut], int]:
    filters: list[Any] = []
    if is_active is not None:
        filters.append(Course.is_active == is_active)
    if search:
        filters.append(Course.title.ilike(escape_like(search), escape="\\"))

    base: Select[Any] = select(Course.id).where(*filters)
    total = int(await session.scalar(select(func.count()).select_from(base.subquery())) or 0)

    modules, lessons, groups = _counts()
    rows = (
        await session.execute(
            select(Course, modules, lessons, groups)
            .where(*filters)
            .order_by(Course.is_active.desc(), Course.title, Course.id)
            .limit(params.limit)
            .offset(params.offset)
        )
    ).all()
    return [_course_out(c, m, ls, g) for c, m, ls, g in rows], total


async def get_course(session: AsyncSession, course_id: uuid.UUID) -> Course:
    course = await session.get(Course, course_id)
    if course is None:
        raise NotFound("COURSE_NOT_FOUND", "Course not found")
    return course


async def course_detail(session: AsyncSession, course_id: uuid.UUID) -> CourseDetail:
    course = await session.scalar(
        select(Course)
        .where(Course.id == course_id)
        .options(selectinload(Course.modules).selectinload(CourseModule.lessons))
        .execution_options(populate_existing=True)
    )
    if course is None:
        raise NotFound("COURSE_NOT_FOUND", "Course not found")
    groups = int(
        await session.scalar(select(func.count(Group.id)).where(Group.course_id == course.id)) or 0
    )
    modules = [ModuleOut.model_validate(m) for m in course.modules]
    base = _course_out(
        course, len(modules), sum(len(m.lessons) for m in modules), groups
    ).model_dump()
    return CourseDetail(**base, modules=modules)


async def create_course(
    session: AsyncSession, principal: Principal, data: CourseCreate
) -> CourseDetail:
    course = Course(
        title=data.title,
        description=data.description,
        duration_months=data.duration_months,
        created_by=principal.id,
    )
    session.add(course)
    await session.flush()
    _audit(
        session,
        principal,
        "course.create",
        "course",
        course.id,
        {"after": _course_snapshot(course)},
    )
    await session.commit()
    return await course_detail(session, course.id)


async def update_course(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID, data: CourseUpdate
) -> CourseDetail:
    course = await get_course(session, course_id)
    before = _course_snapshot(course)
    fields = data.model_fields_set
    if data.title is not None:
        course.title = data.title
    if "description" in fields:
        course.description = data.description
    if "duration_months" in fields:
        course.duration_months = data.duration_months
    if data.is_active is not None:
        course.is_active = data.is_active
    changes = diff(before, _course_snapshot(course))
    if changes["after"]:
        _audit(session, principal, "course.update", "course", course.id, changes)
    await session.commit()
    return await course_detail(session, course.id)


# ---------------------------------------------------------------------------
# Modules
# ---------------------------------------------------------------------------


async def _get_module(session: AsyncSession, module_id: uuid.UUID) -> CourseModule:
    module = await session.get(CourseModule, module_id)
    if module is None:
        raise NotFound("MODULE_NOT_FOUND", "Module not found")
    return module


async def _next_position(
    session: AsyncSession, column: Any, parent: Any, parent_id: uuid.UUID
) -> int:
    current = await session.scalar(select(func.max(column)).where(parent == parent_id))
    return int(current or 0) + 1


async def create_module(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID, data: ModuleCreate
) -> CourseDetail:
    course = await get_course(session, course_id)
    # Lock the course row so two concurrent inserts cannot pick the same position.
    await session.execute(select(Course.id).where(Course.id == course.id).with_for_update())
    position = await _next_position(
        session, CourseModule.position, CourseModule.course_id, course.id
    )
    module = CourseModule(course_id=course.id, title=data.title, position=position)
    session.add(module)
    await session.flush()
    _audit(
        session,
        principal,
        "module.create",
        "module",
        module.id,
        {"after": {"course_id": str(course.id), "title": module.title}},
    )
    await session.commit()
    return await course_detail(session, course.id)


async def update_module(
    session: AsyncSession, principal: Principal, module_id: uuid.UUID, data: ModuleUpdate
) -> CourseDetail:
    module = await _get_module(session, module_id)
    if module.title != data.title:
        _audit(
            session,
            principal,
            "module.update",
            "module",
            module.id,
            {"before": {"title": module.title}, "after": {"title": data.title}},
        )
        module.title = data.title
        await session.commit()
    return await course_detail(session, module.course_id)


async def delete_module(
    session: AsyncSession, principal: Principal, module_id: uuid.UUID
) -> CourseDetail:
    module = await _get_module(session, module_id)
    has_lessons = await session.scalar(
        select(Lesson.id).where(Lesson.module_id == module.id).limit(1)
    )
    if has_lessons:
        raise Conflict("MODULE_NOT_EMPTY", "Delete or move the module's lessons first")
    course_id = module.course_id
    _audit(
        session,
        principal,
        "module.delete",
        "module",
        module.id,
        {"before": {"title": module.title}},
    )
    await session.delete(module)
    await session.commit()
    return await course_detail(session, course_id)


async def _apply_order(items: list[Any], ids: list[uuid.UUID], code: str) -> None:
    by_id = {item.id: item for item in items}
    if set(by_id) != set(ids):
        raise BadRequest(code, "The list must contain every item exactly once")
    for position, item_id in enumerate(ids, start=1):
        by_id[item_id].position = position


async def reorder_modules(
    session: AsyncSession, principal: Principal, course_id: uuid.UUID, data: ReorderIn
) -> CourseDetail:
    course = await get_course(session, course_id)
    modules = list(
        await session.scalars(
            select(CourseModule).where(CourseModule.course_id == course.id).with_for_update()
        )
    )
    await _apply_order(modules, data.ids, "INVALID_ORDER")
    _audit(session, principal, "module.reorder", "course", course.id, {"after": {"ids": data.ids}})
    await session.commit()  # the unique constraint is deferred until here
    return await course_detail(session, course.id)


# ---------------------------------------------------------------------------
# Lessons
# ---------------------------------------------------------------------------


async def get_lesson(session: AsyncSession, lesson_id: uuid.UUID) -> Lesson:
    lesson = await session.get(Lesson, lesson_id)
    if lesson is None:
        raise NotFound("LESSON_NOT_FOUND", "Lesson not found")
    return lesson


async def create_lesson(
    session: AsyncSession, principal: Principal, module_id: uuid.UUID, data: LessonCreate
) -> Lesson:
    module = await _get_module(session, module_id)
    await session.execute(
        select(CourseModule.id).where(CourseModule.id == module.id).with_for_update()
    )
    position = await _next_position(session, Lesson.position, Lesson.module_id, module.id)
    lesson = Lesson(
        module_id=module.id,
        title=data.title,
        content=data.content,
        position=position,
        created_by=principal.id,
    )
    session.add(lesson)
    await session.flush()
    _audit(
        session,
        principal,
        "lesson.create",
        "lesson",
        lesson.id,
        {"after": {"module_id": str(module.id), "title": lesson.title}},
    )
    await session.commit()
    await session.refresh(lesson)
    return lesson


async def update_lesson(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID, data: LessonUpdate
) -> Lesson:
    lesson = await get_lesson(session, lesson_id)
    changes: dict[str, Any] = {"before": {}, "after": {}}
    if data.title is not None and data.title != lesson.title:
        changes["before"]["title"], changes["after"]["title"] = lesson.title, data.title
        lesson.title = data.title
    if data.content is not None and data.content != lesson.content:
        # Content can be long; the audit log records that it changed, not the text itself.
        changes["after"]["content_changed"] = True
        lesson.content = data.content
    if changes["after"]:
        _audit(session, principal, "lesson.update", "lesson", lesson.id, changes)
        await session.commit()
        await session.refresh(lesson)
    return lesson


async def delete_lesson(session: AsyncSession, principal: Principal, lesson_id: uuid.UUID) -> None:
    lesson = await get_lesson(session, lesson_id)
    released = await session.scalar(
        select(LessonRelease.id).where(LessonRelease.lesson_id == lesson.id).limit(1)
    )
    if released:
        raise Conflict("LESSON_RELEASED", "A lesson already released to a group cannot be deleted")
    _audit(
        session,
        principal,
        "lesson.delete",
        "lesson",
        lesson.id,
        {"before": {"title": lesson.title}},
    )
    await session.delete(lesson)
    await session.commit()


async def reorder_lessons(
    session: AsyncSession, principal: Principal, module_id: uuid.UUID, data: ReorderIn
) -> CourseDetail:
    module = await _get_module(session, module_id)
    lessons = list(
        await session.scalars(select(Lesson).where(Lesson.module_id == module.id).with_for_update())
    )
    await _apply_order(lessons, data.ids, "INVALID_ORDER")
    _audit(session, principal, "lesson.reorder", "module", module.id, {"after": {"ids": data.ids}})
    await session.commit()
    return await course_detail(session, module.course_id)
