"""Data-scope rules: which rows a principal may see or act on.

Scopes come from the role (roles.data_scope), not from role names, so new scopes can be
added without touching endpoints. Out-of-scope objects are reported as 404 so their
existence is not leaked.
"""

import uuid

from sqlalchemy import ColumnElement, false, true

from app.core.errors import BadRequest, Forbidden
from app.core.permissions import Principal
from app.modules.access.models import DataScope
from app.modules.users.models import User


def user_scope_condition(principal: Principal) -> ColumnElement[bool]:
    """SQL condition restricting a User query to what the principal may see."""
    match principal.data_scope:
        case DataScope.ALL:
            return true()
        case DataScope.BRANCH:
            return User.branch_id == principal.user.branch_id
        case DataScope.OWN_GROUPS:
            # Phase 2: students of groups taught by this teacher. Groups do not exist yet,
            # so a teacher currently sees no other users.
            return false()
        case DataScope.SELF:
            return User.id == principal.id


def can_access_user(principal: Principal, target: User) -> bool:
    match principal.data_scope:
        case DataScope.ALL:
            return True
        case DataScope.BRANCH:
            return target.branch_id == principal.user.branch_id
        case DataScope.OWN_GROUPS:
            return False  # Phase 2
        case DataScope.SELF:
            return target.id == principal.id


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
