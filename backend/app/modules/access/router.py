import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.permissions import Principal, compute_permissions, require_permission
from app.modules.access import service
from app.modules.access.models import OverrideEffect, Permission, Role
from app.modules.access.schemas import (
    OverrideIn,
    OverridesUpdate,
    PermissionOut,
    RoleCreate,
    RoleOut,
    RoleUpdate,
    UserPermissionsOut,
)
from app.modules.users import service as users_service

router = APIRouter(tags=["access"])


def _role_out(role: Role) -> RoleOut:
    return RoleOut(
        id=role.id,
        name=role.name,
        description=role.description,
        is_system=role.is_system,
        user_type=role.user_type,
        data_scope=role.data_scope,
        permissions=sorted(role.permission_codes),
    )


@router.get("/permissions", response_model=list[PermissionOut])
async def list_permissions(
    _: Principal = Depends(require_permission("role.view")),
    session: AsyncSession = Depends(get_session),
) -> list[Permission]:
    return list(
        await session.scalars(select(Permission).order_by(Permission.category, Permission.code))
    )


@router.get("/roles", response_model=list[RoleOut])
async def list_roles(
    _: Principal = Depends(require_permission("role.view")),
    session: AsyncSession = Depends(get_session),
) -> list[RoleOut]:
    return [_role_out(r) for r in await service.list_roles(session)]


@router.get("/roles/{role_id}", response_model=RoleOut)
async def get_role(
    role_id: uuid.UUID,
    _: Principal = Depends(require_permission("role.view")),
    session: AsyncSession = Depends(get_session),
) -> RoleOut:
    return _role_out(await service.get_role(session, role_id))


@router.post("/roles", response_model=RoleOut, status_code=status.HTTP_201_CREATED)
async def create_role(
    data: RoleCreate,
    principal: Principal = Depends(require_permission("role.manage")),
    session: AsyncSession = Depends(get_session),
) -> RoleOut:
    return _role_out(await service.create_role(session, principal, data))


@router.patch("/roles/{role_id}", response_model=RoleOut)
async def update_role(
    role_id: uuid.UUID,
    data: RoleUpdate,
    principal: Principal = Depends(require_permission("role.manage")),
    session: AsyncSession = Depends(get_session),
) -> RoleOut:
    return _role_out(await service.update_role(session, principal, role_id, data))


@router.delete("/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_role(
    role_id: uuid.UUID,
    principal: Principal = Depends(require_permission("role.manage")),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.delete_role(session, principal, role_id)


async def _permissions_out(session: AsyncSession, user_id: uuid.UUID) -> UserPermissionsOut:
    user = await users_service.get_user(session, user_id)
    overrides = await service.get_overrides(session, user.id)
    return UserPermissionsOut(
        user_id=user.id,
        role_id=user.role_id,
        role_permissions=sorted(user.role.permission_codes),
        overrides=[
            OverrideIn(code=c, effect=OverrideEffect(e)) for c, e in sorted(overrides.items())
        ],
        effective=sorted(await compute_permissions(session, user)),
    )


@router.get("/staff/{user_id}/permissions", response_model=UserPermissionsOut)
async def get_staff_permissions(
    user_id: uuid.UUID,
    principal: Principal = Depends(require_permission("staff.view")),
    session: AsyncSession = Depends(get_session),
) -> UserPermissionsOut:
    await users_service.get_staff_in_scope(session, principal, user_id)
    return await _permissions_out(session, user_id)


@router.put("/staff/{user_id}/permissions", response_model=UserPermissionsOut)
async def set_staff_permissions(
    user_id: uuid.UUID,
    data: OverridesUpdate,
    principal: Principal = Depends(require_permission("staff.manage_permissions")),
    session: AsyncSession = Depends(get_session),
) -> UserPermissionsOut:
    target = await users_service.get_staff_in_scope(session, principal, user_id)
    await service.set_overrides(session, principal, target, data.overrides)
    return await _permissions_out(session, user_id)
