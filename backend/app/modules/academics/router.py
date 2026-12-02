import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import get_principal
from app.core.pagination import Page, PageParams, page_params
from app.core.permissions import Principal, require_permission
from app.modules.academics import courses, groups
from app.modules.academics.models import Lesson
from app.modules.academics.schemas import (
    CourseCreate,
    CourseDetail,
    CourseOut,
    CourseUpdate,
    GroupCreate,
    GroupLessonOut,
    GroupOut,
    GroupProgress,
    GroupStatusLiteral,
    GroupUpdate,
    LessonCreate,
    LessonOut,
    LessonUpdate,
    MemberAdd,
    MemberOut,
    MemberUpdate,
    ModuleCreate,
    ModuleUpdate,
    MyGroupOut,
    MyLessonBrief,
    MyLessonOut,
    ReleaseIn,
    ReorderIn,
)

courses_router = APIRouter(tags=["courses"])
groups_router = APIRouter(prefix="/groups", tags=["groups"])
cabinet_router = APIRouter(prefix="/me", tags=["cabinet"])

# ---------------------------------------------------------------------------
# Courses
# ---------------------------------------------------------------------------


@courses_router.get("/courses", response_model=Page[CourseOut])
async def list_courses(
    search: str | None = Query(None, max_length=100),
    is_active: bool | None = None,
    params: PageParams = Depends(page_params),
    _: Principal = Depends(require_permission("course.view")),
    session: AsyncSession = Depends(get_session),
) -> Page[CourseOut]:
    items, total = await courses.list_courses(session, params, search, is_active)
    return Page(items=items, total=total)


@courses_router.post("/courses", response_model=CourseDetail, status_code=status.HTTP_201_CREATED)
async def create_course(
    data: CourseCreate,
    principal: Principal = Depends(require_permission("course.manage")),
    session: AsyncSession = Depends(get_session),
) -> CourseDetail:
    return await courses.create_course(session, principal, data)


@courses_router.get("/courses/{course_id}", response_model=CourseDetail)
async def get_course(
    course_id: uuid.UUID,
    _: Principal = Depends(require_permission("course.view")),
    session: AsyncSession = Depends(get_session),
) -> CourseDetail:
    return await courses.course_detail(session, course_id)


@courses_router.patch("/courses/{course_id}", response_model=CourseDetail)
async def update_course(
    course_id: uuid.UUID,
    data: CourseUpdate,
    principal: Principal = Depends(require_permission("course.manage")),
    session: AsyncSession = Depends(get_session),
) -> CourseDetail:
    return await courses.update_course(session, principal, course_id, data)


@courses_router.post(
    "/courses/{course_id}/modules", response_model=CourseDetail, status_code=status.HTTP_201_CREATED
)
async def create_module(
    course_id: uuid.UUID,
    data: ModuleCreate,
    principal: Principal = Depends(require_permission("lesson.manage")),
    session: AsyncSession = Depends(get_session),
) -> CourseDetail:
    return await courses.create_module(session, principal, course_id, data)


@courses_router.put("/courses/{course_id}/modules/order", response_model=CourseDetail)
async def reorder_modules(
    course_id: uuid.UUID,
    data: ReorderIn,
    principal: Principal = Depends(require_permission("lesson.manage")),
    session: AsyncSession = Depends(get_session),
) -> CourseDetail:
    return await courses.reorder_modules(session, principal, course_id, data)


@courses_router.patch("/modules/{module_id}", response_model=CourseDetail)
async def update_module(
    module_id: uuid.UUID,
    data: ModuleUpdate,
    principal: Principal = Depends(require_permission("lesson.manage")),
    session: AsyncSession = Depends(get_session),
) -> CourseDetail:
    return await courses.update_module(session, principal, module_id, data)


@courses_router.delete("/modules/{module_id}", response_model=CourseDetail)
async def delete_module(
    module_id: uuid.UUID,
    principal: Principal = Depends(require_permission("lesson.manage")),
    session: AsyncSession = Depends(get_session),
) -> CourseDetail:
    return await courses.delete_module(session, principal, module_id)


@courses_router.post(
    "/modules/{module_id}/lessons", response_model=LessonOut, status_code=status.HTTP_201_CREATED
)
async def create_lesson(
    module_id: uuid.UUID,
    data: LessonCreate,
    principal: Principal = Depends(require_permission("lesson.manage")),
    session: AsyncSession = Depends(get_session),
) -> Lesson:
    return await courses.create_lesson(session, principal, module_id, data)


@courses_router.put("/modules/{module_id}/lessons/order", response_model=CourseDetail)
async def reorder_lessons(
    module_id: uuid.UUID,
    data: ReorderIn,
    principal: Principal = Depends(require_permission("lesson.manage")),
    session: AsyncSession = Depends(get_session),
) -> CourseDetail:
    return await courses.reorder_lessons(session, principal, module_id, data)


@courses_router.get("/lessons/{lesson_id}", response_model=LessonOut)
async def get_lesson(
    lesson_id: uuid.UUID,
    _: Principal = Depends(require_permission("course.view")),
    session: AsyncSession = Depends(get_session),
) -> Lesson:
    return await courses.get_lesson(session, lesson_id)


@courses_router.patch("/lessons/{lesson_id}", response_model=LessonOut)
async def update_lesson(
    lesson_id: uuid.UUID,
    data: LessonUpdate,
    principal: Principal = Depends(require_permission("lesson.manage")),
    session: AsyncSession = Depends(get_session),
) -> Lesson:
    return await courses.update_lesson(session, principal, lesson_id, data)


@courses_router.delete("/lessons/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lesson(
    lesson_id: uuid.UUID,
    principal: Principal = Depends(require_permission("lesson.manage")),
    session: AsyncSession = Depends(get_session),
) -> None:
    await courses.delete_lesson(session, principal, lesson_id)


# ---------------------------------------------------------------------------
# Groups
# ---------------------------------------------------------------------------


@groups_router.get("", response_model=Page[GroupOut])
async def list_groups(
    search: str | None = Query(None, max_length=64),
    status_: GroupStatusLiteral | None = Query(None, alias="status"),
    course_id: uuid.UUID | None = None,
    teacher_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    params: PageParams = Depends(page_params),
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> Page[GroupOut]:
    items, total = await groups.list_groups(
        session,
        principal,
        params,
        search=search,
        status=status_,
        course_id=course_id,
        teacher_id=teacher_id,
        branch_id=branch_id,
    )
    return Page(items=items, total=total)


@groups_router.post("", response_model=GroupOut, status_code=status.HTTP_201_CREATED)
async def create_group(
    data: GroupCreate,
    principal: Principal = Depends(require_permission("group.manage")),
    session: AsyncSession = Depends(get_session),
) -> GroupOut:
    return await groups.create_group(session, principal, data)


@groups_router.get("/{group_id}", response_model=GroupOut)
async def get_group(
    group_id: uuid.UUID,
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> GroupOut:
    return await groups.group_out(session, await groups.get_group(session, principal, group_id))


@groups_router.patch("/{group_id}", response_model=GroupOut)
async def update_group(
    group_id: uuid.UUID,
    data: GroupUpdate,
    principal: Principal = Depends(require_permission("group.manage")),
    session: AsyncSession = Depends(get_session),
) -> GroupOut:
    return await groups.update_group(session, principal, group_id, data)


@groups_router.get("/{group_id}/students", response_model=list[MemberOut])
async def list_members(
    group_id: uuid.UUID,
    include_left: bool = False,
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> list[MemberOut]:
    return await groups.list_members(session, principal, group_id, include_left)


@groups_router.post(
    "/{group_id}/students", response_model=MemberOut, status_code=status.HTTP_201_CREATED
)
async def add_member(
    group_id: uuid.UUID,
    data: MemberAdd,
    principal: Principal = Depends(require_permission("group.manage_members")),
    session: AsyncSession = Depends(get_session),
) -> MemberOut:
    return await groups.add_member(session, principal, group_id, data.student_id)


@groups_router.patch("/{group_id}/students/{member_id}", response_model=MemberOut)
async def update_member(
    group_id: uuid.UUID,
    member_id: uuid.UUID,
    data: MemberUpdate,
    principal: Principal = Depends(require_permission("group.manage_members")),
    session: AsyncSession = Depends(get_session),
) -> MemberOut:
    return await groups.update_member(session, principal, group_id, member_id, data.status)


@groups_router.get("/{group_id}/lessons", response_model=list[GroupLessonOut])
async def group_lessons(
    group_id: uuid.UUID,
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> list[GroupLessonOut]:
    return await groups.group_lessons(session, principal, group_id)


@groups_router.post(
    "/{group_id}/releases",
    response_model=list[GroupLessonOut],
    status_code=status.HTTP_201_CREATED,
)
async def release_lesson(
    group_id: uuid.UUID,
    data: ReleaseIn,
    principal: Principal = Depends(require_permission("lesson.release")),
    session: AsyncSession = Depends(get_session),
) -> list[GroupLessonOut]:
    return await groups.release_lesson(session, principal, group_id, data.lesson_id)


@groups_router.get("/{group_id}/progress", response_model=GroupProgress)
async def group_progress(
    group_id: uuid.UUID,
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> GroupProgress:
    return await groups.group_progress(session, principal, group_id)


# ---------------------------------------------------------------------------
# Student cabinet
# ---------------------------------------------------------------------------


@cabinet_router.get("/groups", response_model=list[MyGroupOut])
async def my_groups(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> list[MyGroupOut]:
    return await groups.my_groups(session, principal)


@cabinet_router.get("/groups/{group_id}/lessons", response_model=list[MyLessonBrief])
async def my_group_lessons(
    group_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> list[MyLessonBrief]:
    return await groups.my_group_lessons(session, principal, group_id)


@cabinet_router.get("/lessons/{lesson_id}", response_model=MyLessonOut)
async def my_lesson(
    lesson_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> MyLessonOut:
    return await groups.my_lesson(session, principal, lesson_id)


@cabinet_router.post("/lessons/{lesson_id}/complete", response_model=MyLessonOut)
async def complete_lesson(
    lesson_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> MyLessonOut:
    return await groups.complete_lesson(session, principal, lesson_id)
