"""Permission registry sync, role templates, per-user overrides and anti-escalation rules."""

import uuid
from dataclasses import dataclass

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.errors import BadRequest, Conflict, Forbidden, NotFound
from app.core.permissions import Principal, compute_permissions, invalidate_permissions
from app.modules.access.models import (
    DataScope,
    OverrideEffect,
    Permission,
    Role,
    RolePermission,
    UserPermission,
    UserType,
)
from app.modules.access.registry import ALL_CODES, PERMISSIONS, ROLE_TEMPLATES
from app.modules.access.schemas import OverrideIn, RoleCreate, RoleUpdate
from app.modules.users.models import User

_SYNC_LOCK_ID = 7_310_001  # arbitrary constant for pg_advisory_xact_lock

# ---------------------------------------------------------------------------
# Registry sync
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SyncResult:
    added: list[str]
    removed: list[str]
    roles_created: list[str]


async def sync_registry(session: AsyncSession) -> SyncResult:
    """Make the DB match the code registry. Safe to run concurrently and repeatedly."""
    await session.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": _SYNC_LOCK_ID})

    existing = {p.code: p for p in await session.scalars(select(Permission))}
    added: list[str] = []
    for pdef in PERMISSIONS:
        perm = existing.get(pdef.code)
        if perm is None:
            session.add(
                Permission(
                    code=pdef.code,
                    category=pdef.category,
                    description=pdef.description,
                    is_dangerous=pdef.is_dangerous,
                )
            )
            added.append(pdef.code)
        else:
            perm.category = pdef.category
            perm.description = pdef.description
            perm.is_dangerous = pdef.is_dangerous

    removed = sorted(set(existing) - ALL_CODES)
    if removed:
        # role_permissions / user_permissions rows go away via ON DELETE CASCADE.
        await session.execute(delete(Permission).where(Permission.code.in_(removed)))
        record_audit(
            session,
            actor_id=None,
            action="permission.registry_remove",
            entity_type="permission",
            changes={"removed": removed},
        )
    await session.flush()

    roles = {r.name: r for r in await session.scalars(select(Role))}
    created: list[str] = []
    for template in ROLE_TEMPLATES:
        role = roles.get(template.name)
        if role is None:
            role = Role(
                name=template.name,
                description=template.description,
                is_system=template.is_system,
                user_type=template.user_type,
                data_scope=template.data_scope,
                permissions=[
                    RolePermission(permission_code=c) for c in sorted(template.permissions)
                ],
            )
            session.add(role)
            created.append(template.name)
        elif template.is_system and role.permission_codes != template.permissions:
            # System roles are immutable; re-apply the code definition.
            role.permissions = [
                RolePermission(permission_code=c) for c in sorted(template.permissions)
            ]
            role.version += 1
        if removed and role.id is not None:
            role.version += 1
    await session.commit()
    return SyncResult(added=added, removed=removed, roles_created=created)


async def get_role_by_name(session: AsyncSession, name: str) -> Role:
    role = await session.scalar(select(Role).where(Role.name == name))
    if role is None:
        raise RuntimeError(f"Role {name!r} missing; run `python -m app.cli sync-permissions`")
    return role


# ---------------------------------------------------------------------------
# Anti-escalation
# ---------------------------------------------------------------------------


def assert_can_hand_out(principal: Principal, codes: set[str] | frozenset[str]) -> None:
    """A non-owner may only grant/deny/assign permissions they themselves hold."""
    if principal.is_owner:
        return
    missing = sorted(set(codes) - principal.permissions)
    if missing:
        raise Forbidden(
            "PERMISSION_ESCALATION",
            "You cannot hand out permissions you do not have",
            details={"permissions": missing},
        )


async def assert_can_manage_user(session: AsyncSession, principal: Principal, target: User) -> None:
    """Rules for acting on another account (update, deactivate, reset password, permissions).

    - Only an owner can modify an owner.
    - A non-owner cannot manage their own account through admin endpoints.
    - A non-owner can only manage users whose effective permissions are a subset of theirs.
    """
    if target.is_owner and not principal.is_owner:
        raise Forbidden("CANNOT_MANAGE_OWNER", "Only an owner can modify an owner")
    if principal.is_owner:
        return
    if target.id == principal.id:
        raise Forbidden("CANNOT_MANAGE_SELF", "You cannot manage your own account here")
    target_perms = await compute_permissions(session, target)
    if not target_perms <= principal.permissions:
        raise Forbidden(
            "INSUFFICIENT_PRIVILEGES",
            "This user has permissions you do not have",
            details={"permissions": sorted(target_perms - principal.permissions)},
        )


_SCOPE_RANK = {DataScope.SELF: 0, DataScope.OWN_GROUPS: 1, DataScope.BRANCH: 2, DataScope.ALL: 3}


def assert_scope_allowed(principal: Principal, scope: str) -> None:
    """A non-owner cannot create or assign a data scope wider than their own."""
    if principal.is_owner:
        return
    if _SCOPE_RANK[DataScope(scope)] > _SCOPE_RANK[principal.data_scope]:
        raise Forbidden("SCOPE_ESCALATION", "You cannot use a data scope wider than your own")


async def assert_role_assignable(principal: Principal, role: Role, user_type: UserType) -> None:
    if role.user_type != user_type:
        raise BadRequest("ROLE_USER_TYPE_MISMATCH", "Role does not match the account type")
    if role.user_type == UserType.OWNER and not principal.is_owner:
        raise Forbidden("CANNOT_MANAGE_OWNER", "Only an owner can assign the Owner role")
    assert_can_hand_out(principal, role.permission_codes)
    assert_scope_allowed(principal, role.data_scope)


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------


async def list_roles(session: AsyncSession) -> list[Role]:
    return list(await session.scalars(select(Role).order_by(Role.name)))


async def get_role(session: AsyncSession, role_id: uuid.UUID) -> Role:
    role = await session.get(Role, role_id)
    if role is None:
        raise NotFound("ROLE_NOT_FOUND", "Role not found")
    return role


def _validate_codes(codes: set[str]) -> None:
    unknown = sorted(codes - ALL_CODES)
    if unknown:
        raise BadRequest(
            "UNKNOWN_PERMISSION", "Unknown permission codes", details={"codes": unknown}
        )


def _role_snapshot(role: Role) -> dict[str, object]:
    return {
        "name": role.name,
        "description": role.description,
        "data_scope": role.data_scope,
        "permissions": sorted(role.permission_codes),
    }


async def create_role(session: AsyncSession, principal: Principal, data: RoleCreate) -> Role:
    codes = set(data.permissions)
    _validate_codes(codes)
    assert_can_hand_out(principal, codes)
    assert_scope_allowed(principal, data.data_scope)
    if await session.scalar(select(Role.id).where(Role.name == data.name)):
        raise Conflict("ROLE_NAME_TAKEN", "A role with this name already exists")
    role = Role(
        name=data.name,
        description=data.description,
        is_system=False,
        user_type=UserType.STAFF,
        data_scope=data.data_scope,
        created_by=principal.id,
        permissions=[RolePermission(permission_code=c) for c in sorted(codes)],
    )
    session.add(role)
    await session.flush()
    record_audit(
        session,
        actor_id=principal.id,
        action="role.create",
        entity_type="role",
        entity_id=role.id,
        changes={"after": _role_snapshot(role)},
    )
    await session.commit()
    return role


async def update_role(
    session: AsyncSession, principal: Principal, role_id: uuid.UUID, data: RoleUpdate
) -> Role:
    role = await get_role(session, role_id)
    if role.is_system:
        raise Forbidden("SYSTEM_ROLE_IMMUTABLE", "System roles cannot be changed")
    before = _role_snapshot(role)

    if data.name is not None and data.name != role.name:
        if await session.scalar(select(Role.id).where(Role.name == data.name)):
            raise Conflict("ROLE_NAME_TAKEN", "A role with this name already exists")
        role.name = data.name
    if data.description is not None:
        role.description = data.description
    if data.data_scope is not None:
        assert_scope_allowed(principal, data.data_scope)
        role.data_scope = data.data_scope
    if data.permissions is not None:
        new_codes = set(data.permissions)
        _validate_codes(new_codes)
        # Adding or removing a permission both count as handing it out.
        assert_can_hand_out(principal, new_codes ^ role.permission_codes)
        role.permissions = [RolePermission(permission_code=c) for c in sorted(new_codes)]

    after = _role_snapshot(role)
    if after != before:
        role.version += 1  # invalidates every holder's cached permissions
        record_audit(
            session,
            actor_id=principal.id,
            action="role.update",
            entity_type="role",
            entity_id=role.id,
            changes={"before": before, "after": after},
        )
    await session.commit()
    return role


async def delete_role(session: AsyncSession, principal: Principal, role_id: uuid.UUID) -> None:
    role = await get_role(session, role_id)
    if role.is_system:
        raise Forbidden("SYSTEM_ROLE_IMMUTABLE", "System roles cannot be deleted")
    assert_can_hand_out(principal, role.permission_codes)
    in_use = await session.scalar(select(func.count()).where(User.role_id == role.id))
    if in_use:
        raise Conflict("ROLE_IN_USE", "Role is assigned to users", details={"users": in_use})
    record_audit(
        session,
        actor_id=principal.id,
        action="role.delete",
        entity_type="role",
        entity_id=role.id,
        changes={"before": _role_snapshot(role)},
    )
    await session.delete(role)
    await session.commit()


# ---------------------------------------------------------------------------
# Per-user overrides
# ---------------------------------------------------------------------------


async def get_overrides(session: AsyncSession, user_id: uuid.UUID) -> dict[str, str]:
    rows = await session.execute(
        select(UserPermission.permission_code, UserPermission.effect).where(
            UserPermission.user_id == user_id
        )
    )
    return {code: effect for code, effect in rows.all()}


async def set_overrides(
    session: AsyncSession, principal: Principal, target: User, overrides: list[OverrideIn]
) -> dict[str, str]:
    """Replace the target's overrides with `overrides`. One audit entry per changed code."""
    if target.is_owner:
        raise Forbidden("OWNER_CANNOT_BE_RESTRICTED", "Owner permissions cannot be changed")
    if target.is_student:
        raise BadRequest("STUDENT_NO_PERMISSIONS", "Students cannot have permission overrides")
    await assert_can_manage_user(session, principal, target)

    desired = {o.code: o.effect.value for o in overrides}
    if len(desired) != len(overrides):
        raise BadRequest("DUPLICATE_PERMISSION", "Each permission may appear only once")
    _validate_codes(set(desired))

    current = await get_overrides(session, target.id)
    changed = {
        code for code in set(desired) | set(current) if desired.get(code) != current.get(code)
    }
    if not changed:
        return current
    assert_can_hand_out(principal, changed)

    await session.execute(delete(UserPermission).where(UserPermission.user_id == target.id))
    for code, effect in sorted(desired.items()):
        session.add(
            UserPermission(
                user_id=target.id, permission_code=code, effect=effect, created_by=principal.id
            )
        )
    for code in sorted(changed):
        new = desired.get(code)
        action = {
            OverrideEffect.GRANT.value: "permission.grant",
            OverrideEffect.DENY.value: "permission.deny",
            None: "permission.override_remove",
        }[new]
        record_audit(
            session,
            actor_id=principal.id,
            action=action,
            entity_type="user",
            entity_id=target.id,
            branch_id=target.branch_id,
            changes={"permission": code, "before": current.get(code), "after": new},
        )
    await session.commit()
    await invalidate_permissions(target.id)
    return desired
