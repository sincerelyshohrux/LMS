"""Staff and student accounts: create, update, activate/deactivate, password reset."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import diff, record_audit
from app.core.errors import BadRequest, Conflict, NotFound
from app.core.pagination import PageParams, paginate
from app.core.permissions import Principal, invalidate_permissions
from app.core.scope import (
    can_access_branch,
    can_access_user,
    resolve_branch_for_create,
    user_scope_condition,
)
from app.core.security import generate_password, hash_password, validate_password_policy
from app.modules.academics.models import (
    OPEN_GROUP_STATUSES,
    Group,
    GroupStudent,
    MembershipStatus,
)
from app.modules.access import service as access_service
from app.modules.access.models import UserType
from app.modules.access.registry import STUDENT_ROLE
from app.modules.auth.models import RefreshToken
from app.modules.branches.models import Branch
from app.modules.users.models import User
from app.modules.users.schemas import (
    StaffCreate,
    StaffUpdate,
    StudentCreate,
    StudentUpdate,
    _CreateBase,
    _UpdateBase,
)

STAFF_TYPES = (UserType.OWNER.value, UserType.STAFF.value)


def snapshot(user: User) -> dict[str, Any]:
    """Allow-listed fields for audit logs. Never includes password_hash or tokens."""
    return {
        "full_name": user.full_name,
        "phone": user.phone,
        "username": user.username,
        "email": user.email,
        "branch_id": str(user.branch_id) if user.branch_id else None,
        "role_id": str(user.role_id),
        "is_active": user.is_active,
    }


# ---------------------------------------------------------------------------
# Lookups
# ---------------------------------------------------------------------------


async def get_user(session: AsyncSession, user_id: uuid.UUID) -> User:
    user = await session.get(User, user_id)
    if user is None:
        raise NotFound("USER_NOT_FOUND", "User not found")
    return user


async def get_staff_in_scope(
    session: AsyncSession, principal: Principal, user_id: uuid.UUID
) -> User:
    user = await session.get(User, user_id)
    if (
        user is None
        or user.user_type not in STAFF_TYPES
        or not await can_access_user(session, principal, user)
    ):
        raise NotFound("STAFF_NOT_FOUND", "Staff member not found")
    return user


async def get_student_in_scope(
    session: AsyncSession, principal: Principal, user_id: uuid.UUID
) -> User:
    user = await session.get(User, user_id)
    if user is None or not user.is_student or not await can_access_user(session, principal, user):
        raise NotFound("STUDENT_NOT_FOUND", "Student not found")
    return user


def _list_stmt(
    principal: Principal,
    types: tuple[str, ...],
    search: str | None,
    is_active: bool | None,
    branch_id: uuid.UUID | None = None,
) -> Select[User]:
    stmt = select(User).where(User.user_type.in_(types), user_scope_condition(principal))
    if branch_id is not None:
        stmt = stmt.where(User.branch_id == branch_id)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    if search:
        escaped = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        stmt = stmt.where(
            or_(
                User.full_name.ilike(pattern, escape="\\"),
                User.phone.ilike(pattern, escape="\\"),
                User.username.ilike(pattern, escape="\\"),
            )
        )
    return stmt.order_by(User.created_at.desc(), User.id)


async def list_staff(
    session: AsyncSession,
    principal: Principal,
    params: PageParams,
    search: str | None = None,
    is_active: bool | None = None,
    branch_id: uuid.UUID | None = None,
) -> tuple[list[User], int]:
    stmt = _list_stmt(principal, STAFF_TYPES, search, is_active, branch_id)
    return await paginate(session, stmt, params)


async def list_students(
    session: AsyncSession,
    principal: Principal,
    params: PageParams,
    search: str | None = None,
    is_active: bool | None = None,
    branch_id: uuid.UUID | None = None,
) -> tuple[list[User], int]:
    stmt = _list_stmt(principal, (UserType.STUDENT.value,), search, is_active, branch_id)
    return await paginate(session, stmt, params)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _assert_identifiers_free(
    session: AsyncSession, phone: str | None, username: str | None, exclude: uuid.UUID | None = None
) -> None:
    for column, value, code in (
        (User.phone, phone, "PHONE_TAKEN"),
        (User.username, username, "USERNAME_TAKEN"),
    ):
        if value is None:
            continue
        stmt = select(User.id).where(column == value)
        if exclude is not None:
            stmt = stmt.where(User.id != exclude)
        if await session.scalar(stmt):
            raise Conflict(code, "Already used by another account")


async def _assert_branch_usable(
    session: AsyncSession, principal: Principal, branch_id: uuid.UUID
) -> None:
    branch = await session.get(Branch, branch_id)
    if branch is None or not branch.is_active or not can_access_branch(principal, branch_id):
        raise BadRequest("BRANCH_NOT_FOUND", "Branch not found or inactive")


def _initial_password(data: _CreateBase) -> tuple[str, str | None]:
    """Return (password, generated_password_or_None)."""
    if data.password:
        validate_password_policy(data.password, username=data.username, phone=data.phone)
        return data.password, None
    generated = generate_password()
    return generated, generated


async def _commit_unique(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        message = str(exc.orig)
        if "uq_users_phone" in message:
            raise Conflict("PHONE_TAKEN", "Already used by another account") from exc
        if "uq_users_username" in message:
            raise Conflict("USERNAME_TAKEN", "Already used by another account") from exc
        raise


async def _has_open_groups(session: AsyncSession, user: User) -> bool:
    """Teacher of a planned/active group, or a current member of any group."""
    if user.is_student:
        stmt = select(GroupStudent.id).where(
            GroupStudent.student_id == user.id, GroupStudent.status != MembershipStatus.LEFT
        )
    else:
        stmt = select(Group.id).where(
            Group.teacher_id == user.id, Group.status.in_(OPEN_GROUP_STATUSES)
        )
    return await session.scalar(stmt.limit(1)) is not None


async def _revoke_sessions(session: AsyncSession, user: User) -> None:
    """Invalidate every token of the user: bump token_version and revoke refresh tokens."""
    user.token_version += 1
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------


async def create_staff(
    session: AsyncSession, principal: Principal, data: StaffCreate
) -> tuple[User, str | None]:
    branch_id = resolve_branch_for_create(principal, data.branch_id)
    await _assert_branch_usable(session, principal, branch_id)
    role = await access_service.get_role(session, data.role_id)
    await access_service.assert_role_assignable(principal, role, UserType.STAFF)
    await _assert_identifiers_free(session, data.phone, data.username)
    password, generated = _initial_password(data)

    user = User(
        branch_id=branch_id,
        role_id=role.id,
        user_type=UserType.STAFF,
        full_name=data.full_name,
        phone=data.phone,
        username=data.username,
        email=str(data.email) if data.email else None,
        password_hash=hash_password(password),
        must_change_password=True,
        can_change_password=True,
        created_by=principal.id,
    )
    session.add(user)
    await session.flush()
    record_audit(
        session,
        actor_id=principal.id,
        action="staff.create",
        entity_type="user",
        entity_id=user.id,
        branch_id=branch_id,
        changes={"after": snapshot(user)},
    )
    await _commit_unique(session)
    await session.refresh(user)
    return user, generated


async def create_student(
    session: AsyncSession, principal: Principal, data: StudentCreate
) -> tuple[User, str | None]:
    branch_id = resolve_branch_for_create(principal, data.branch_id)
    await _assert_branch_usable(session, principal, branch_id)
    role = await access_service.get_role_by_name(session, STUDENT_ROLE)
    await _assert_identifiers_free(session, data.phone, data.username)
    password, generated = _initial_password(data)

    user = User(
        branch_id=branch_id,
        role_id=role.id,
        user_type=UserType.STUDENT,
        full_name=data.full_name,
        phone=data.phone,
        username=data.username,
        email=str(data.email) if data.email else None,
        password_hash=hash_password(password),
        must_change_password=False,
        can_change_password=False,
        created_by=principal.id,
    )
    session.add(user)
    await session.flush()
    record_audit(
        session,
        actor_id=principal.id,
        action="student.create",
        entity_type="user",
        entity_id=user.id,
        branch_id=branch_id,
        changes={"after": snapshot(user)},
    )
    await _commit_unique(session)
    await session.refresh(user)
    return user, generated


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------


async def _apply_common_update(
    session: AsyncSession, principal: Principal, user: User, data: _UpdateBase
) -> None:
    fields = data.model_fields_set
    if "phone" in fields or "username" in fields:
        phone = data.phone if "phone" in fields else user.phone
        username = data.username if "username" in fields else user.username
        if phone is None and username is None:
            raise BadRequest("LOGIN_IDENTIFIER_REQUIRED", "Either phone or username is required")
        await _assert_identifiers_free(session, phone, username, exclude=user.id)
        user.phone, user.username = phone, username
    if "full_name" in fields and data.full_name is not None:
        user.full_name = data.full_name
    if "email" in fields:
        user.email = str(data.email) if data.email else None
    if "branch_id" in fields and data.branch_id is not None and data.branch_id != user.branch_id:
        if user.is_owner:
            raise BadRequest("OWNER_HAS_NO_BRANCH", "Owners are not bound to a branch")
        await _assert_branch_usable(session, principal, data.branch_id)
        # Groups belong to a branch; moving someone would leave them in a foreign group.
        if await _has_open_groups(session, user):
            raise Conflict("USER_HAS_OPEN_GROUPS", "Remove the user from their groups first")
        user.branch_id = data.branch_id


async def update_staff(
    session: AsyncSession, principal: Principal, user_id: uuid.UUID, data: StaffUpdate
) -> User:
    user = await get_staff_in_scope(session, principal, user_id)
    await access_service.assert_can_manage_user(session, principal, user)
    before = snapshot(user)
    await _apply_common_update(session, principal, user, data)

    role_changed = False
    if data.role_id is not None and data.role_id != user.role_id:
        if user.is_owner:
            raise BadRequest("OWNER_ROLE_FIXED", "The owner's role cannot be changed")
        role = await access_service.get_role(session, data.role_id)
        await access_service.assert_role_assignable(principal, role, UserType.STAFF)
        user.role_id = role.id
        await _revoke_sessions(session, user)
        role_changed = True

    changes = diff(before, snapshot(user))
    if changes["after"]:
        record_audit(
            session,
            actor_id=principal.id,
            action="staff.role_change" if role_changed else "staff.update",
            entity_type="user",
            entity_id=user.id,
            branch_id=user.branch_id,
            changes=changes,
        )
    await _commit_unique(session)
    if role_changed:
        await invalidate_permissions(user.id)
    await session.refresh(user)
    return user


async def update_student(
    session: AsyncSession, principal: Principal, user_id: uuid.UUID, data: StudentUpdate
) -> User:
    user = await get_student_in_scope(session, principal, user_id)
    before = snapshot(user)
    await _apply_common_update(session, principal, user, data)
    changes = diff(before, snapshot(user))
    if changes["after"]:
        record_audit(
            session,
            actor_id=principal.id,
            action="student.update",
            entity_type="user",
            entity_id=user.id,
            branch_id=user.branch_id,
            changes=changes,
        )
    await _commit_unique(session)
    await session.refresh(user)
    return user


# ---------------------------------------------------------------------------
# Activate / deactivate
# ---------------------------------------------------------------------------


async def _assert_not_last_owner(session: AsyncSession, user: User) -> None:
    # Lock all active owners so two owners cannot deactivate each other concurrently.
    owners = (
        await session.scalars(
            select(User.id)
            .where(User.user_type == UserType.OWNER, User.is_active.is_(True))
            .with_for_update()
        )
    ).all()
    if list(owners) == [user.id]:
        raise Conflict("LAST_OWNER", "At least one active owner must remain")


async def set_active(session: AsyncSession, principal: Principal, user: User, active: bool) -> User:
    if user.is_active == active:
        return user
    if not user.is_student:
        await access_service.assert_can_manage_user(session, principal, user)
    if not active and user.is_owner:
        await _assert_not_last_owner(session, user)
    # SPEC open question 3 (default): reassign a teacher's groups before deactivating them.
    if not active and not user.is_student and await _has_open_groups(session, user):
        raise Conflict("TEACHER_HAS_OPEN_GROUPS", "Reassign this teacher's groups first")
    user.is_active = active
    if not active:
        await _revoke_sessions(session, user)
    kind = "student" if user.is_student else "staff"
    record_audit(
        session,
        actor_id=principal.id,
        action=f"{kind}.{'activate' if active else 'deactivate'}",
        entity_type="user",
        entity_id=user.id,
        branch_id=user.branch_id,
        changes={"before": {"is_active": not active}, "after": {"is_active": active}},
    )
    await session.commit()
    await invalidate_permissions(user.id)
    await session.refresh(user)
    return user


# ---------------------------------------------------------------------------
# Password reset (by staff)
# ---------------------------------------------------------------------------


async def reset_password(
    session: AsyncSession, principal: Principal, user: User, manual_password: str | None
) -> str | None:
    """Set a new password for someone else. Returns the generated password (shown once)."""
    if not user.is_student:
        await access_service.assert_can_manage_user(session, principal, user)
    if manual_password:
        validate_password_policy(manual_password, username=user.username, phone=user.phone)
        password, generated = manual_password, None
    else:
        generated = generate_password()
        password = generated

    user.password_hash = hash_password(password)
    user.password_changed_at = datetime.now(UTC)
    user.failed_login_count = 0
    user.locked_until = None
    # Staff must replace a password someone else knows; students never can (SPEC FIX-1/6).
    user.must_change_password = not user.is_student
    await _revoke_sessions(session, user)
    record_audit(
        session,
        actor_id=principal.id,
        action="password.reset",
        entity_type="user",
        entity_id=user.id,
        branch_id=user.branch_id,
        changes={"user_type": user.user_type, "generated": generated is not None},
    )
    await session.commit()
    return generated


async def count_active_owners(session: AsyncSession) -> int:
    return int(
        await session.scalar(
            select(func.count()).where(User.user_type == UserType.OWNER, User.is_active.is_(True))
        )
        or 0
    )
