"""Data-scope rules: which rows a principal may see or act on.

Scopes come from the role (roles.data_scope), not from role names, so new scopes can be
added without touching endpoints. Out-of-scope objects are reported as 404 so their
existence is not leaked.
"""

import uuid

from sqlalchemy import ColumnElement, Select, false, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequest, Forbidden
from app.core.permissions import Principal
from app.modules.academics.models import Group, GroupStudent, MembershipStatus
from app.modules.access.models import DataScope
from app.modules.users.models import User


def _taught_student_ids(teacher_id: uuid.UUID) -> Select[uuid.UUID]:
    """Students with a current (not left) membership in a group this teacher runs."""
    return (
        select(GroupStudent.student_id)
        .join(Group, Group.id == GroupStudent.group_id)
        .where(Group.teacher_id == teacher_id, GroupStudent.status != MembershipStatus.LEFT)
    )


def user_scope_condition(principal: Principal) -> ColumnElement[bool]:
    """SQL condition restricting a User query to what the principal may see."""
    match principal.data_scope:
        case DataScope.ALL:
            return true()
        case DataScope.BRANCH:
            return User.branch_id == principal.user.branch_id
        case DataScope.OWN_GROUPS:
            # Themselves plus the students of the groups they teach.
            return or_(User.id == principal.id, User.id.in_(_taught_student_ids(principal.id)))
        case DataScope.SELF:
            return User.id == principal.id


async def can_access_user(session: AsyncSession, principal: Principal, target: User) -> bool:
    match principal.data_scope:
        case DataScope.ALL:
            return True
        case DataScope.BRANCH:
            return target.branch_id == principal.user.branch_id
        case DataScope.OWN_GROUPS:
            if target.id == principal.id:
                return True
            stmt = _taught_student_ids(principal.id).where(GroupStudent.student_id == target.id)
            return await session.scalar(stmt.limit(1)) is not None
        case DataScope.SELF:
            return target.id == principal.id


def group_scope_condition(principal: Principal) -> ColumnElement[bool]:
    """SQL condition restricting a Group query to what the principal may see."""
    match principal.data_scope:
        case DataScope.ALL:
            return true()
        case DataScope.BRANCH:
            return Group.branch_id == principal.user.branch_id
        case DataScope.OWN_GROUPS:
            return Group.teacher_id == principal.id
        case DataScope.SELF:
            return false()  # students use the cabinet endpoints


def can_access_group(principal: Principal, group: Group) -> bool:
    match principal.data_scope:
        case DataScope.ALL:
            return True
        case DataScope.BRANCH:
            return group.branch_id == principal.user.branch_id
        case DataScope.OWN_GROUPS:
            return group.teacher_id == principal.id
        case DataScope.SELF:
            return False


def resolve_branch_for_create(principal: Principal, requested: uuid.UUID | None) -> uuid.UUID:
    """Branch for a newly created record. Branch-scoped users can only use their own branch."""
    if principal.data_scope == DataScope.ALL:
        if requested is None:
            raise BadRequest("BRANCH_REQUIRED", "branch_id is required")
        return requested
    own = principal.user.branch_id
    if own is None or (requested is not None and requested != own):
        raise Forbidden("BRANCH_OUT_OF_SCOPE", "You can only use your own branch")
    return own


def can_access_branch(principal: Principal, branch_id: uuid.UUID) -> bool:
    return principal.data_scope == DataScope.ALL or principal.user.branch_id == branch_id
