import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.permissions import Principal, require_permission
from app.modules.branches import service
from app.modules.branches.models import Branch
from app.modules.branches.schemas import BranchCreate, BranchOut, BranchUpdate

router = APIRouter(prefix="/branches", tags=["branches"])


@router.get("", response_model=list[BranchOut])
async def list_branches(
    principal: Principal = Depends(require_permission("branch.view")),
    session: AsyncSession = Depends(get_session),
) -> list[Branch]:
    return await service.list_branches(session, principal)


@router.post("", response_model=BranchOut, status_code=status.HTTP_201_CREATED)
async def create_branch(
    data: BranchCreate,
    principal: Principal = Depends(require_permission("branch.manage")),
    session: AsyncSession = Depends(get_session),
) -> Branch:
    return await service.create_branch(session, principal, data)


@router.get("/{branch_id}", response_model=BranchOut)
async def get_branch(
    branch_id: uuid.UUID,
    principal: Principal = Depends(require_permission("branch.view")),
    session: AsyncSession = Depends(get_session),
) -> Branch:
    return await service.get_branch(session, principal, branch_id)


@router.patch("/{branch_id}", response_model=BranchOut)
async def update_branch(
    branch_id: uuid.UUID,
    data: BranchUpdate,
    principal: Principal = Depends(require_permission("branch.manage")),
    session: AsyncSession = Depends(get_session),
) -> Branch:
    return await service.update_branch(session, principal, branch_id, data)
