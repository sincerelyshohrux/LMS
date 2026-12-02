import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.pagination import Page, PageParams, page_params
from app.core.permissions import Principal, require_permission
from app.modules.users import service
from app.modules.users.schemas import (
    PasswordResetIn,
    PasswordResetOut,
    StaffCreate,
    StaffUpdate,
    StudentCreate,
    StudentUpdate,
    UserCreatedOut,
    UserOut,
)

staff_router = APIRouter(prefix="/staff", tags=["staff"])
students_router = APIRouter(prefix="/students", tags=["students"])


# ---------------------------------------------------------------------------
# Staff
# ---------------------------------------------------------------------------


@staff_router.get("", response_model=Page[UserOut])
async def list_staff(
    search: str | None = Query(None, max_length=100),
    is_active: bool | None = None,
    branch_id: uuid.UUID | None = None,
    params: PageParams = Depends(page_params),
    principal: Principal = Depends(require_permission("staff.view")),
    session: AsyncSession = Depends(get_session),
) -> Page[UserOut]:
    items, total = await service.list_staff(
        session, principal, params, search, is_active, branch_id
    )
    return Page(items=[UserOut.model_validate(u) for u in items], total=total)


@staff_router.post("", response_model=UserCreatedOut, status_code=status.HTTP_201_CREATED)
async def create_staff(
    data: StaffCreate,
    principal: Principal = Depends(require_permission("staff.create")),
    session: AsyncSession = Depends(get_session),
) -> UserCreatedOut:
    user, generated = await service.create_staff(session, principal, data)
    return UserCreatedOut(user=UserOut.model_validate(user), generated_password=generated)


@staff_router.get("/{user_id}", response_model=UserOut)
async def get_staff(
    user_id: uuid.UUID,
    principal: Principal = Depends(require_permission("staff.view")),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    return UserOut.model_validate(await service.get_staff_in_scope(session, principal, user_id))


@staff_router.patch("/{user_id}", response_model=UserOut)
async def update_staff(
    user_id: uuid.UUID,
    data: StaffUpdate,
    principal: Principal = Depends(require_permission("staff.update")),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    return UserOut.model_validate(await service.update_staff(session, principal, user_id, data))


@staff_router.post("/{user_id}/deactivate", response_model=UserOut)
async def deactivate_staff(
    user_id: uuid.UUID,
    principal: Principal = Depends(require_permission("staff.deactivate")),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    user = await service.get_staff_in_scope(session, principal, user_id)
    return UserOut.model_validate(await service.set_active(session, principal, user, False))


@staff_router.post("/{user_id}/activate", response_model=UserOut)
async def activate_staff(
    user_id: uuid.UUID,
    principal: Principal = Depends(require_permission("staff.deactivate")),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    user = await service.get_staff_in_scope(session, principal, user_id)
    return UserOut.model_validate(await service.set_active(session, principal, user, True))


@staff_router.post("/{user_id}/reset-password", response_model=PasswordResetOut)
async def reset_staff_password(
    user_id: uuid.UUID,
    data: PasswordResetIn | None = None,
    principal: Principal = Depends(require_permission("staff.reset_password")),
    session: AsyncSession = Depends(get_session),
) -> PasswordResetOut:
    user = await service.get_staff_in_scope(session, principal, user_id)
    generated = await service.reset_password(
        session, principal, user, data.password if data else None
    )
    return PasswordResetOut(generated_password=generated)


# ---------------------------------------------------------------------------
# Students
# ---------------------------------------------------------------------------


@students_router.get("", response_model=Page[UserOut])
async def list_students(
    search: str | None = Query(None, max_length=100),
    is_active: bool | None = None,
    branch_id: uuid.UUID | None = None,
    params: PageParams = Depends(page_params),
    principal: Principal = Depends(require_permission("student.view")),
    session: AsyncSession = Depends(get_session),
) -> Page[UserOut]:
    items, total = await service.list_students(
        session, principal, params, search, is_active, branch_id
    )
    return Page(items=[UserOut.model_validate(u) for u in items], total=total)


@students_router.post("", response_model=UserCreatedOut, status_code=status.HTTP_201_CREATED)
async def create_student(
    data: StudentCreate,
    principal: Principal = Depends(require_permission("student.create")),
    session: AsyncSession = Depends(get_session),
) -> UserCreatedOut:
    user, generated = await service.create_student(session, principal, data)
    return UserCreatedOut(user=UserOut.model_validate(user), generated_password=generated)


@students_router.get("/{user_id}", response_model=UserOut)
async def get_student(
    user_id: uuid.UUID,
    principal: Principal = Depends(require_permission("student.view")),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    return UserOut.model_validate(await service.get_student_in_scope(session, principal, user_id))


@students_router.patch("/{user_id}", response_model=UserOut)
async def update_student(
    user_id: uuid.UUID,
    data: StudentUpdate,
    principal: Principal = Depends(require_permission("student.update")),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    return UserOut.model_validate(await service.update_student(session, principal, user_id, data))


@students_router.post("/{user_id}/deactivate", response_model=UserOut)
async def deactivate_student(
    user_id: uuid.UUID,
    principal: Principal = Depends(require_permission("student.deactivate")),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    user = await service.get_student_in_scope(session, principal, user_id)
    return UserOut.model_validate(await service.set_active(session, principal, user, False))


@students_router.post("/{user_id}/activate", response_model=UserOut)
async def activate_student(
    user_id: uuid.UUID,
    principal: Principal = Depends(require_permission("student.deactivate")),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    user = await service.get_student_in_scope(session, principal, user_id)
    return UserOut.model_validate(await service.set_active(session, principal, user, True))


@students_router.post("/{user_id}/reset-password", response_model=PasswordResetOut)
async def reset_student_password(
    user_id: uuid.UUID,
    data: PasswordResetIn | None = None,
    principal: Principal = Depends(require_permission("student.reset_password")),
    session: AsyncSession = Depends(get_session),
) -> PasswordResetOut:
    user = await service.get_student_in_scope(session, principal, user_id)
    generated = await service.reset_password(
        session, principal, user, data.password if data else None
    )
    return PasswordResetOut(generated_password=generated)
