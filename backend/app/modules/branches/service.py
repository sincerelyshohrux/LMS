import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import diff, record_audit
from app.core.errors import Conflict, NotFound
from app.core.permissions import Principal
from app.core.scope import can_access_branch
from app.modules.access.models import DataScope
from app.modules.branches.models import Branch
from app.modules.branches.schemas import BranchCreate, BranchUpdate


def _snapshot(branch: Branch) -> dict[str, Any]:
    return {"name": branch.name, "address": branch.address, "is_active": branch.is_active}


async def list_branches(session: AsyncSession, principal: Principal) -> list[Branch]:
    stmt = select(Branch).order_by(Branch.name)
    if principal.data_scope != DataScope.ALL:
        stmt = stmt.where(Branch.id == principal.user.branch_id)
    return list(await session.scalars(stmt))


async def get_branch(session: AsyncSession, principal: Principal, branch_id: uuid.UUID) -> Branch:
    branch = await session.get(Branch, branch_id)
    if branch is None or not can_access_branch(principal, branch.id):
        raise NotFound("BRANCH_NOT_FOUND", "Branch not found")
    return branch


async def _assert_name_free(
    session: AsyncSession, name: str, exclude: uuid.UUID | None = None
) -> None:
    stmt = select(Branch.id).where(Branch.name == name)
    if exclude is not None:
        stmt = stmt.where(Branch.id != exclude)
    if await session.scalar(stmt):
        raise Conflict("BRANCH_NAME_TAKEN", "A branch with this name already exists")


async def create_branch(session: AsyncSession, principal: Principal, data: BranchCreate) -> Branch:
    await _assert_name_free(session, data.name)
    branch = Branch(name=data.name, address=data.address, created_by=principal.id)
    session.add(branch)
    await session.flush()
    record_audit(
        session,
        actor_id=principal.id,
        action="branch.create",
        entity_type="branch",
        entity_id=branch.id,
        branch_id=branch.id,
        changes={"after": _snapshot(branch)},
    )
    await session.commit()
    return branch


async def update_branch(
    session: AsyncSession, principal: Principal, branch_id: uuid.UUID, data: BranchUpdate
) -> Branch:
    branch = await get_branch(session, principal, branch_id)
    before = _snapshot(branch)
    if data.name is not None and data.name != branch.name:
        await _assert_name_free(session, data.name, exclude=branch.id)
        branch.name = data.name
    if "address" in data.model_fields_set:
        branch.address = data.address
    if data.is_active is not None:
        branch.is_active = data.is_active
    changes = diff(before, _snapshot(branch))
    if changes["after"]:
        record_audit(
            session,
            actor_id=principal.id,
            action="branch.update",
            entity_type="branch",
            entity_id=branch.id,
            branch_id=branch.id,
            changes=changes,
        )
    await session.commit()
    return branch
