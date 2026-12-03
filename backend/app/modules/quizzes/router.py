import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import get_principal
from app.core.permissions import Principal, require_permission
from app.modules.quizzes import service
from app.modules.quizzes.schemas import (
    AnswersIn,
    AttemptOut,
    MyQuizDetail,
    MyQuizOut,
    QuestionsIn,
    QuizDetail,
    QuizOut,
    QuizSettings,
    QuizUpdate,
    StudentResultRow,
)

quizzes_router = APIRouter(tags=["quizzes"])

# -- staff -------------------------------------------------------------------


@quizzes_router.get("/groups/{group_id}/quizzes", response_model=list[QuizOut])
async def list_group_quizzes(
    group_id: uuid.UUID,
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> list[QuizOut]:
    return await service.list_group_quizzes(session, principal, group_id)


@quizzes_router.post(
    "/groups/{group_id}/quizzes", response_model=QuizDetail, status_code=status.HTTP_201_CREATED
)
async def create_quiz(
    group_id: uuid.UUID,
    data: QuizSettings,
    principal: Principal = Depends(require_permission("quiz.manage")),
    session: AsyncSession = Depends(get_session),
) -> QuizDetail:
    return await service.create_quiz(session, principal, group_id, data)


@quizzes_router.get("/quizzes/{quiz_id}", response_model=QuizDetail)
async def get_quiz(
    quiz_id: uuid.UUID,
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> QuizDetail:
    return await service.get_quiz(session, principal, quiz_id)


@quizzes_router.patch("/quizzes/{quiz_id}", response_model=QuizDetail)
async def update_quiz(
    quiz_id: uuid.UUID,
    data: QuizUpdate,
    principal: Principal = Depends(require_permission("quiz.manage")),
    session: AsyncSession = Depends(get_session),
) -> QuizDetail:
    return await service.update_quiz(session, principal, quiz_id, data)


@quizzes_router.delete("/quizzes/{quiz_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_quiz(
    quiz_id: uuid.UUID,
    principal: Principal = Depends(require_permission("quiz.manage")),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.delete_quiz(session, principal, quiz_id)


@quizzes_router.put("/quizzes/{quiz_id}/questions", response_model=QuizDetail)
async def set_questions(
    quiz_id: uuid.UUID,
    data: QuestionsIn,
    principal: Principal = Depends(require_permission("quiz.manage")),
    session: AsyncSession = Depends(get_session),
) -> QuizDetail:
    """Replace all questions of a draft quiz (order = position)."""
    return await service.set_questions(session, principal, quiz_id, data)


@quizzes_router.post("/quizzes/{quiz_id}/publish", response_model=QuizDetail)
async def publish_quiz(
    quiz_id: uuid.UUID,
    principal: Principal = Depends(require_permission("quiz.manage")),
    session: AsyncSession = Depends(get_session),
) -> QuizDetail:
    return await service.publish(session, principal, quiz_id)


@quizzes_router.post("/quizzes/{quiz_id}/unpublish", response_model=QuizDetail)
async def unpublish_quiz(
    quiz_id: uuid.UUID,
    principal: Principal = Depends(require_permission("quiz.manage")),
    session: AsyncSession = Depends(get_session),
) -> QuizDetail:
    return await service.unpublish(session, principal, quiz_id)


@quizzes_router.get("/quizzes/{quiz_id}/results", response_model=list[StudentResultRow])
async def quiz_results(
    quiz_id: uuid.UUID,
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> list[StudentResultRow]:
    return await service.results(session, principal, quiz_id)


@quizzes_router.get("/quiz-attempts/{attempt_id}", response_model=AttemptOut)
async def staff_attempt(
    attempt_id: uuid.UUID,
    principal: Principal = Depends(require_permission("group.view")),
    session: AsyncSession = Depends(get_session),
) -> AttemptOut:
    return await service.staff_attempt(session, principal, attempt_id)


# -- student -----------------------------------------------------------------


@quizzes_router.get("/me/quizzes", response_model=list[MyQuizOut])
async def my_quizzes(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> list[MyQuizOut]:
    return await service.my_quizzes(session, principal)


@quizzes_router.get("/me/quizzes/{quiz_id}", response_model=MyQuizDetail)
async def my_quiz(
    quiz_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> MyQuizDetail:
    return await service.my_quiz(session, principal, quiz_id)


@quizzes_router.post(
    "/me/quizzes/{quiz_id}/attempts", response_model=AttemptOut, status_code=status.HTTP_201_CREATED
)
async def start_attempt(
    quiz_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> AttemptOut:
    """Start an attempt, or return the one already in progress."""
    return await service.start_attempt(session, principal, quiz_id)


@quizzes_router.get("/me/quiz-attempts/{attempt_id}", response_model=AttemptOut)
async def my_attempt(
    attempt_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> AttemptOut:
    return await service.my_attempt(session, principal, attempt_id)


@quizzes_router.put("/me/quiz-attempts/{attempt_id}/answers", response_model=AttemptOut)
async def save_answers(
    attempt_id: uuid.UUID,
    data: AnswersIn,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> AttemptOut:
    """Autosave: merge the given answers (null or empty clears one)."""
    return await service.save_answers(session, principal, attempt_id, data)


@quizzes_router.post("/me/quiz-attempts/{attempt_id}/submit", response_model=AttemptOut)
async def submit_attempt(
    attempt_id: uuid.UUID,
    data: AnswersIn,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> AttemptOut:
    return await service.submit_attempt(session, principal, attempt_id, data)
