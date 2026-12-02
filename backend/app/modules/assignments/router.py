import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import get_principal
from app.core.pagination import Page, PageParams, page_params
from app.core.permissions import Principal, require_permission
from app.modules.assignments import service
from app.modules.assignments.schemas import (
    AssignmentCreate,
    AssignmentOut,
    AssignmentUpdate,
    GradeIn,
    MyAssignmentDetail,
    MyAssignmentOut,
    PendingSubmission,
    ReturnIn,
    StudentSubmissionRow,
    SubmissionCreate,
    SubmissionOut,
)

assignments_router = APIRouter(tags=["assignments"])

# ---------------------------------------------------------------------------
# Staff
# ---------------------------------------------------------------------------


@assignments_router.get("/groups/{group_id}/assignments", response_model=list[AssignmentOut])
async def list_group_assignments(
    group_id: uuid.UUID,
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> list[AssignmentOut]:
    return await service.list_group_assignments(session, principal, group_id)


@assignments_router.post(
    "/groups/{group_id}/assignments",
    response_model=AssignmentOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_assignment(
    group_id: uuid.UUID,
    data: AssignmentCreate,
    principal: Principal = Depends(require_permission("assignment.manage")),
    session: AsyncSession = Depends(get_session),
) -> AssignmentOut:
    return await service.create_assignment(session, principal, group_id, data)


@assignments_router.get("/assignments/{assignment_id}", response_model=AssignmentOut)
async def get_assignment(
    assignment_id: uuid.UUID,
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> AssignmentOut:
    return await service.get_assignment(session, principal, assignment_id)


@assignments_router.patch("/assignments/{assignment_id}", response_model=AssignmentOut)
async def update_assignment(
    assignment_id: uuid.UUID,
    data: AssignmentUpdate,
    principal: Principal = Depends(require_permission("assignment.manage")),
    session: AsyncSession = Depends(get_session),
) -> AssignmentOut:
    return await service.update_assignment(session, principal, assignment_id, data)


@assignments_router.delete("/assignments/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_assignment(
    assignment_id: uuid.UUID,
    principal: Principal = Depends(require_permission("assignment.manage")),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.delete_assignment(session, principal, assignment_id)


@assignments_router.get(
    "/assignments/{assignment_id}/submissions", response_model=list[StudentSubmissionRow]
)
async def assignment_submissions(
    assignment_id: uuid.UUID,
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> list[StudentSubmissionRow]:
    return await service.assignment_submissions(session, principal, assignment_id)


@assignments_router.get(
    "/assignments/{assignment_id}/students/{student_id}/submissions",
    response_model=list[SubmissionOut],
)
async def student_history(
    assignment_id: uuid.UUID,
    student_id: uuid.UUID,
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> list[SubmissionOut]:
    return await service.student_history(session, principal, assignment_id, student_id)


@assignments_router.get("/submissions/pending", response_model=Page[PendingSubmission])
async def pending_submissions(
    group_id: uuid.UUID | None = None,
    params: PageParams = Depends(page_params),
    principal: Principal = Depends(require_permission("submission.grade")),
    session: AsyncSession = Depends(get_session),
) -> Page[PendingSubmission]:
    items, total = await service.pending_queue(session, principal, params, group_id)
    return Page(items=items, total=total)


@assignments_router.post("/submissions/{submission_id}/grade", response_model=SubmissionOut)
async def grade_submission(
    submission_id: uuid.UUID,
    data: GradeIn,
    principal: Principal = Depends(require_permission("submission.grade")),
    session: AsyncSession = Depends(get_session),
) -> SubmissionOut:
    return await service.grade_submission(session, principal, submission_id, data)


@assignments_router.post("/submissions/{submission_id}/return", response_model=SubmissionOut)
async def return_submission(
    submission_id: uuid.UUID,
    data: ReturnIn,
    principal: Principal = Depends(require_permission("submission.grade")),
    session: AsyncSession = Depends(get_session),
) -> SubmissionOut:
    return await service.return_submission(session, principal, submission_id, data)


# ---------------------------------------------------------------------------
# Student cabinet
# ---------------------------------------------------------------------------


@assignments_router.get("/me/assignments", response_model=list[MyAssignmentOut], tags=["cabinet"])
async def my_assignments(
    group_id: uuid.UUID | None = Query(None),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> list[MyAssignmentOut]:
    return await service.my_assignments(session, principal, group_id)


@assignments_router.get(
    "/me/assignments/{assignment_id}", response_model=MyAssignmentDetail, tags=["cabinet"]
)
async def my_assignment(
    assignment_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> MyAssignmentDetail:
    return await service.my_assignment(session, principal, assignment_id)


@assignments_router.post(
    "/me/assignments/{assignment_id}/submissions",
    response_model=MyAssignmentDetail,
    status_code=status.HTTP_201_CREATED,
    tags=["cabinet"],
)
async def submit(
    assignment_id: uuid.UUID,
    data: SubmissionCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> MyAssignmentDetail:
    return await service.submit(session, principal, assignment_id, data)
