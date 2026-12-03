"""Quizzes: drafting, publishing, timed attempts and automatic grading.

Rules:
- Questions are edited only while the quiz is a draft. Publishing needs at least one
  question and a closing time in the future; unpublishing is possible until someone starts.
- A student starts an attempt while the quiz is open, has attempts left and is an active
  member. An attempt expires at min(start + time limit, closing time). Answers are saved as
  the student goes; an attempt is graded on submit, or with its saved answers once it has
  expired (checked whenever it is read, so no background job is needed).
- Grading: single choice = the correct option; multiple choice = exactly the correct set
  (all or nothing); text = any accepted answer, ignoring case and extra spaces.
- Students always see their score; correct answers only as the quiz's `reveal` allows.
"""

import random
import secrets
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import diff, record_audit
from app.core.errors import BadRequest, Conflict, NotFound
from app.core.permissions import Principal
from app.core.scope import can_access_group
from app.modules.academics.groups import _active_group_ids, assert_student
from app.modules.academics.models import (
    OPEN_GROUP_STATUSES,
    Group,
    GroupStudent,
    MembershipStatus,
)
from app.modules.academics.schemas import PersonBrief
from app.modules.quizzes.models import (
    QuestionKind,
    Quiz,
    QuizAttempt,
    QuizQuestion,
    QuizStatus,
    Reveal,
)
from app.modules.quizzes.schemas import (
    AnswersIn,
    AttemptBrief,
    AttemptOut,
    MyQuizDetail,
    MyQuizOut,
    MyQuizStateLiteral,
    OptionOut,
    QuestionOut,
    QuestionResult,
    QuestionsIn,
    QuizDetail,
    QuizOut,
    QuizSettings,
    QuizUpdate,
    StudentResultRow,
)
from app.modules.rewards import auto as auto_coins
from app.modules.rewards.models import CoinReason
from app.modules.users.models import User

# Network latency allowance after an attempt's deadline.
GRACE = timedelta(seconds=30)


def _now() -> datetime:
    return datetime.now(UTC)


def _not_found() -> NotFound:
    return NotFound("QUIZ_NOT_FOUND", "Quiz not found")


def _attempt_not_found() -> NotFound:
    return NotFound("ATTEMPT_NOT_FOUND", "Attempt not found")


# ---------------------------------------------------------------------------
# Grading
# ---------------------------------------------------------------------------


def _normalize(value: str) -> str:
    return " ".join(value.split()).casefold()


def grade(question: QuizQuestion, answer: Any) -> bool:
    correct_ids = {o["id"] for o in question.options if o.get("correct")}
    match question.kind:
        case QuestionKind.SINGLE:
            return isinstance(answer, str) and answer in correct_ids
        case QuestionKind.MULTIPLE:
            return isinstance(answer, list) and set(answer) == correct_ids
        case QuestionKind.TEXT:
            accepted = {_normalize(a) for a in question.accepted_answers}
            return isinstance(answer, str) and _normalize(answer) in accepted
    return False


def _results(attempt: QuizAttempt, questions: dict[str, QuizQuestion]) -> list[QuestionResult]:
    out = []
    for qid in attempt.question_order:
        q = questions.get(qid)
        if q is None:
            continue
        answer = attempt.answers.get(qid)
        ok = grade(q, answer)
        out.append(
            QuestionResult(
                question_id=q.id, answer=answer, correct=ok, points=q.points if ok else 0
            )
        )
    return out


def _finalize(attempt: QuizAttempt, questions: dict[str, QuizQuestion], at: datetime) -> None:
    attempt.score = sum(r.points for r in _results(attempt, questions))
    attempt.submitted_at = at


async def _questions(
    session: AsyncSession, quiz_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[QuizQuestion]]:
    by_quiz: dict[uuid.UUID, list[QuizQuestion]] = {qid: [] for qid in quiz_ids}
    if quiz_ids:
        for q in await session.scalars(
            select(QuizQuestion)
            .where(QuizQuestion.quiz_id.in_(list(quiz_ids)))
            .order_by(QuizQuestion.position)
        ):
            by_quiz[q.quiz_id].append(q)
    return by_quiz


async def _question_map(session: AsyncSession, quiz_id: uuid.UUID) -> dict[str, QuizQuestion]:
    return {str(q.id): q for q in (await _questions(session, [quiz_id]))[quiz_id]}


async def _finalize_expired(session: AsyncSession, attempts: Sequence[QuizAttempt]) -> None:
    """Grade open attempts whose time ran out, using the answers saved so far."""
    now = _now()
    expired = [a for a in attempts if a.submitted_at is None and a.expires_at + GRACE < now]
    if not expired:
        return
    questions = await _questions(session, list({a.quiz_id for a in expired}))
    for a in expired:
        _finalize(a, {str(q.id): q for q in questions[a.quiz_id]}, a.expires_at)
        quiz = await session.get(Quiz, a.quiz_id)
        if quiz is not None:
            await _quiz_coins(session, quiz, a)
    await session.commit()


async def _quiz_coins(session: AsyncSession, quiz: Quiz, attempt: QuizAttempt) -> None:
    """A good enough attempt earns the automatic quiz coins (once per quiz)."""
    group = await session.get(Group, quiz.group_id)
    rules = await auto_coins.active_rules(session, group) if group else None
    if group is None or rules is None or not rules.quiz:
        return
    if not auto_coins.reached(attempt.score or 0, attempt.max_score, rules.quiz_percent):
        return
    await auto_coins.sync(
        session,
        group=group,
        student_id=attempt.student_id,
        source=f"quiz:{quiz.id}:{attempt.student_id}",
        reason=CoinReason.QUIZ,
        amount=rules.quiz,
        earned=True,
        note=quiz.title,
    )


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------


def _question_out(q: QuizQuestion, *, reveal: bool) -> QuestionOut:
    return QuestionOut(
        id=q.id,
        position=q.position,
        kind=q.kind,
        prompt=q.prompt,
        points=q.points,
        options=[
            OptionOut(
                id=o["id"], text=o["text"], correct=bool(o.get("correct")) if reveal else None
            )
            for o in q.options
        ],
        accepted_answers=list(q.accepted_answers) if reveal else None,
    )


async def _quiz_outs(
    session: AsyncSession, quizzes: Sequence[Quiz], *, counters: bool
) -> list[QuizOut]:
    if not quizzes:
        return []
    ids = [q.id for q in quizzes]
    totals = {
        qid: (int(n), int(points or 0))
        for qid, n, points in (
            await session.execute(
                select(QuizQuestion.quiz_id, func.count(), func.sum(QuizQuestion.points))
                .where(QuizQuestion.quiz_id.in_(ids))
                .group_by(QuizQuestion.quiz_id)
            )
        ).all()
    }
    names = dict(
        (
            await session.execute(
                select(Group.id, Group.name).where(Group.id.in_({q.group_id for q in quizzes}))
            )
        ).all()
    )
    done: dict[uuid.UUID, int] = {}
    members: dict[uuid.UUID, int] = {}
    if counters:
        done = {
            qid: int(n)
            for qid, n in (
                await session.execute(
                    select(QuizAttempt.quiz_id, func.count(func.distinct(QuizAttempt.student_id)))
                    .where(QuizAttempt.quiz_id.in_(ids), QuizAttempt.submitted_at.is_not(None))
                    .group_by(QuizAttempt.quiz_id)
                )
            ).all()
        }
        members = {
            gid: int(n)
            for gid, n in (
                await session.execute(
                    select(GroupStudent.group_id, func.count())
                    .where(
                        GroupStudent.group_id.in_({q.group_id for q in quizzes}),
                        GroupStudent.status == MembershipStatus.ACTIVE,
                    )
                    .group_by(GroupStudent.group_id)
                )
            ).all()
        }
    return [
        QuizOut(
            id=q.id,
            group_id=q.group_id,
            group_name=names.get(q.group_id, ""),
            title=q.title,
            description=q.description,
            opens_at=q.opens_at,
            closes_at=q.closes_at,
            time_limit_minutes=q.time_limit_minutes,
            max_attempts=q.max_attempts,
            shuffle_questions=q.shuffle_questions,
            reveal=q.reveal,
            status=q.status,
            published_at=q.published_at,
            questions_count=totals.get(q.id, (0, 0))[0],
            max_score=totals.get(q.id, (0, 0))[1],
            created_at=q.created_at,
            students_done=done.get(q.id, 0),
            students_total=members.get(q.group_id, 0),
        )
        for q in quizzes
    ]


def _attempt_brief(a: QuizAttempt) -> AttemptBrief:
    return AttemptBrief(
        id=a.id,
        attempt_no=a.attempt_no,
        started_at=a.started_at,
        expires_at=a.expires_at,
        submitted_at=a.submitted_at,
        score=a.score,
        max_score=a.max_score,
    )


async def _attempt_out(
    session: AsyncSession, attempt: QuizAttempt, *, reveal: bool, with_results: bool
) -> AttemptOut:
    questions = await _question_map(session, attempt.quiz_id)
    student = await session.get(User, attempt.student_id)
    if student is None:
        raise _attempt_not_found()
    ordered = [questions[qid] for qid in attempt.question_order if qid in questions]
    return AttemptOut(
        **_attempt_brief(attempt).model_dump(),
        quiz_id=attempt.quiz_id,
        student=PersonBrief.model_validate(student),
        questions=[_question_out(q, reveal=reveal) for q in ordered],
        answers=dict(attempt.answers),
        results=_results(attempt, questions) if with_results else None,
        server_time=_now(),
    )


def _audit(
    session: AsyncSession,
    principal: Principal,
    action: str,
    group: Group,
    quiz_id: uuid.UUID,
    changes: dict[str, Any] | None = None,
) -> None:
    record_audit(
        session,
        actor_id=principal.id,
        action=action,
        entity_type="quiz",
        entity_id=quiz_id,
        branch_id=group.branch_id,
        changes=changes,
    )


def _snapshot(q: Quiz) -> dict[str, Any]:
    return {
        "title": q.title,
        "opens_at": q.opens_at.isoformat() if q.opens_at else None,
        "closes_at": q.closes_at.isoformat(),
        "time_limit_minutes": q.time_limit_minutes,
        "max_attempts": q.max_attempts,
        "shuffle_questions": q.shuffle_questions,
        "reveal": q.reveal,
    }


# ---------------------------------------------------------------------------
# Staff
# ---------------------------------------------------------------------------


async def _group_for(session: AsyncSession, principal: Principal, group_id: uuid.UUID) -> Group:
    group = await session.get(Group, group_id)
    if group is None or not can_access_group(principal, group):
        raise NotFound("GROUP_NOT_FOUND", "Group not found")
    return group


async def _staff_quiz(
    session: AsyncSession, principal: Principal, quiz_id: uuid.UUID, *, lock: bool = False
) -> tuple[Quiz, Group]:
    quiz = await session.get(Quiz, quiz_id, with_for_update=lock)
    if quiz is None:
        raise _not_found()
    group = await session.get(Group, quiz.group_id)
    if group is None or not can_access_group(principal, group):
        raise _not_found()
    return quiz, group


def _assert_open(group: Group) -> None:
    if group.status not in OPEN_GROUP_STATUSES:
        raise Conflict("GROUP_CLOSED", "The group is finished or archived")


async def _has_attempts(session: AsyncSession, quiz_id: uuid.UUID) -> bool:
    return bool(
        await session.scalar(select(QuizAttempt.id).where(QuizAttempt.quiz_id == quiz_id).limit(1))
    )


async def _detail(session: AsyncSession, quiz: Quiz) -> QuizDetail:
    out = (await _quiz_outs(session, [quiz], counters=True))[0]
    questions = (await _questions(session, [quiz.id]))[quiz.id]
    return QuizDetail(
        **out.model_dump(), questions=[_question_out(q, reveal=True) for q in questions]
    )


async def list_group_quizzes(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID
) -> list[QuizOut]:
    group = await _group_for(session, principal, group_id)
    quizzes = list(
        (
            await session.scalars(
                select(Quiz).where(Quiz.group_id == group.id).order_by(Quiz.closes_at.desc())
            )
        ).all()
    )
    return await _quiz_outs(session, quizzes, counters=True)


async def create_quiz(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID, data: QuizSettings
) -> QuizDetail:
    group = await _group_for(session, principal, group_id)
    _assert_open(group)
    quiz = Quiz(
        group_id=group.id,
        title=data.title.strip(),
        description=data.description,
        opens_at=data.opens_at,
        closes_at=data.closes_at,
        time_limit_minutes=data.time_limit_minutes,
        max_attempts=data.max_attempts,
        shuffle_questions=data.shuffle_questions,
        reveal=data.reveal,
        status=QuizStatus.DRAFT,
        created_by=principal.id,
    )
    session.add(quiz)
    await session.flush()
    _audit(session, principal, "quiz.create", group, quiz.id, {"after": _snapshot(quiz)})
    await session.commit()
    return await _detail(session, quiz)


async def get_quiz(session: AsyncSession, principal: Principal, quiz_id: uuid.UUID) -> QuizDetail:
    quiz, _ = await _staff_quiz(session, principal, quiz_id)
    return await _detail(session, quiz)


async def update_quiz(
    session: AsyncSession, principal: Principal, quiz_id: uuid.UUID, data: QuizUpdate
) -> QuizDetail:
    quiz, group = await _staff_quiz(session, principal, quiz_id, lock=True)
    _assert_open(group)
    before = _snapshot(quiz)
    fields = data.model_fields_set
    if data.title is not None:
        quiz.title = data.title.strip()
    if data.description is not None:
        quiz.description = data.description
    if "opens_at" in fields:
        quiz.opens_at = data.opens_at
    if data.closes_at is not None:
        quiz.closes_at = data.closes_at
    if "time_limit_minutes" in fields:
        quiz.time_limit_minutes = data.time_limit_minutes
    if data.max_attempts is not None:
        quiz.max_attempts = data.max_attempts
    if data.shuffle_questions is not None:
        quiz.shuffle_questions = data.shuffle_questions
    if data.reveal is not None:
        quiz.reveal = data.reveal
    if quiz.opens_at is not None and quiz.opens_at >= quiz.closes_at:
        raise BadRequest("INVALID_WINDOW", "opens_at must be before closes_at")
    changes = diff(before, _snapshot(quiz))
    if changes["after"]:
        _audit(session, principal, "quiz.update", group, quiz.id, changes)
    await session.commit()
    return await _detail(session, quiz)


async def delete_quiz(session: AsyncSession, principal: Principal, quiz_id: uuid.UUID) -> None:
    quiz, group = await _staff_quiz(session, principal, quiz_id, lock=True)
    if await _has_attempts(session, quiz.id):
        raise Conflict("QUIZ_HAS_ATTEMPTS", "Students already took this quiz")
    _audit(session, principal, "quiz.delete", group, quiz.id, {"title": quiz.title})
    await session.delete(quiz)
    await session.commit()


async def set_questions(
    session: AsyncSession, principal: Principal, quiz_id: uuid.UUID, data: QuestionsIn
) -> QuizDetail:
    quiz, group = await _staff_quiz(session, principal, quiz_id, lock=True)
    _assert_open(group)
    if quiz.status != QuizStatus.DRAFT:
        raise Conflict("QUIZ_PUBLISHED", "Unpublish the quiz to change its questions")
    existing = list(
        (await session.scalars(select(QuizQuestion).where(QuizQuestion.quiz_id == quiz.id))).all()
    )
    for q in existing:
        await session.delete(q)
    await session.flush()
    for position, item in enumerate(data.questions, start=1):
        session.add(
            QuizQuestion(
                quiz_id=quiz.id,
                position=position,
                kind=item.kind,
                prompt=item.prompt,
                points=item.points,
                options=[
                    {"id": o.id or secrets.token_hex(4), "text": o.text, "correct": o.correct}
                    for o in item.options
                ],
                accepted_answers=item.accepted_answers,
            )
        )
    _audit(
        session,
        principal,
        "quiz.questions_update",
        group,
        quiz.id,
        {"before": len(existing), "after": len(data.questions)},
    )
    await session.commit()
    return await _detail(session, quiz)


async def publish(session: AsyncSession, principal: Principal, quiz_id: uuid.UUID) -> QuizDetail:
    quiz, group = await _staff_quiz(session, principal, quiz_id, lock=True)
    _assert_open(group)
    if quiz.status == QuizStatus.PUBLISHED:
        return await _detail(session, quiz)
    if not (await _questions(session, [quiz.id]))[quiz.id]:
        raise Conflict("QUIZ_EMPTY", "Add at least one question before publishing")
    if quiz.closes_at <= _now():
        raise BadRequest("CLOSES_IN_PAST", "The closing time has already passed")
    quiz.status = QuizStatus.PUBLISHED
    quiz.published_at = _now()
    _audit(session, principal, "quiz.publish", group, quiz.id)
    await session.commit()
    return await _detail(session, quiz)


async def unpublish(session: AsyncSession, principal: Principal, quiz_id: uuid.UUID) -> QuizDetail:
    quiz, group = await _staff_quiz(session, principal, quiz_id, lock=True)
    if quiz.status == QuizStatus.DRAFT:
        return await _detail(session, quiz)
    if await _has_attempts(session, quiz.id):
        raise Conflict("QUIZ_HAS_ATTEMPTS", "Students already took this quiz")
    quiz.status = QuizStatus.DRAFT
    quiz.published_at = None
    _audit(session, principal, "quiz.unpublish", group, quiz.id)
    await session.commit()
    return await _detail(session, quiz)


async def results(
    session: AsyncSession, principal: Principal, quiz_id: uuid.UUID
) -> list[StudentResultRow]:
    quiz, group = await _staff_quiz(session, principal, quiz_id)
    attempts = list(
        (await session.scalars(select(QuizAttempt).where(QuizAttempt.quiz_id == quiz.id))).all()
    )
    await _finalize_expired(session, attempts)
    memberships = dict(
        (
            await session.execute(
                select(GroupStudent.student_id, GroupStudent.status)
                .where(GroupStudent.group_id == group.id)
                .order_by(GroupStudent.joined_at)
            )
        ).all()
    )
    ids = {sid for sid, st in memberships.items() if st != MembershipStatus.LEFT}
    ids |= {a.student_id for a in attempts}
    users = (
        {u.id: u for u in await session.scalars(select(User).where(User.id.in_(ids)))}
        if ids
        else {}
    )
    rows = []
    for uid, user in sorted(users.items(), key=lambda kv: kv[1].full_name.lower()):
        mine = [a for a in attempts if a.student_id == uid]
        done = [a for a in mine if a.submitted_at is not None]
        best = max(done, key=lambda a: (a.score or 0, -a.attempt_no), default=None)
        rows.append(
            StudentResultRow(
                student=PersonBrief.model_validate(user),
                membership_status=memberships.get(uid),
                attempts=len(done),
                best_score=best.score if best else None,
                last_submitted_at=max(
                    (a.submitted_at for a in done if a.submitted_at), default=None
                ),
                in_progress=any(a.submitted_at is None for a in mine),
                best_attempt_id=best.id if best else None,
            )
        )
    return rows


async def staff_attempt(
    session: AsyncSession, principal: Principal, attempt_id: uuid.UUID
) -> AttemptOut:
    attempt = await session.get(QuizAttempt, attempt_id)
    if attempt is None:
        raise _attempt_not_found()
    try:
        await _staff_quiz(session, principal, attempt.quiz_id)
    except NotFound as exc:
        raise _attempt_not_found() from exc
    await _finalize_expired(session, [attempt])
    return await _attempt_out(session, attempt, reveal=True, with_results=True)


# ---------------------------------------------------------------------------
# Student
# ---------------------------------------------------------------------------


def _my_quizzes_stmt(student_id: uuid.UUID) -> Select[Quiz]:
    return (
        select(Quiz)
        .where(
            Quiz.status == QuizStatus.PUBLISHED,
            Quiz.group_id.in_(_active_group_ids(student_id)),
        )
        .order_by(Quiz.closes_at)
    )


async def _my_quiz(session: AsyncSession, student: User, quiz_id: uuid.UUID) -> Quiz:
    quiz = await session.scalar(_my_quizzes_stmt(student.id).where(Quiz.id == quiz_id))
    if quiz is None:
        raise _not_found()
    return quiz


def _state(quiz: Quiz, attempts: Sequence[QuizAttempt], now: datetime) -> MyQuizStateLiteral:
    if any(a.submitted_at is None for a in attempts):
        return "in_progress"
    if quiz.opens_at is not None and now < quiz.opens_at:
        return "upcoming"
    if now >= quiz.closes_at:
        return "done" if attempts else "closed"
    if len(attempts) >= quiz.max_attempts:
        return "done"
    return "open"


def _revealed(quiz: Quiz, attempt: QuizAttempt, now: datetime) -> bool:
    if attempt.submitted_at is None:
        return False
    match quiz.reveal:
        case Reveal.IMMEDIATELY:
            return True
        case Reveal.AFTER_CLOSE:
            return now >= quiz.closes_at
    return False


async def _my_attempts(
    session: AsyncSession, student_id: uuid.UUID, quiz_ids: Sequence[uuid.UUID]
) -> list[QuizAttempt]:
    if not quiz_ids:
        return []
    attempts = list(
        (
            await session.scalars(
                select(QuizAttempt)
                .where(
                    QuizAttempt.student_id == student_id,
                    QuizAttempt.quiz_id.in_(list(quiz_ids)),
                )
                .order_by(QuizAttempt.attempt_no.desc())
            )
        ).all()
    )
    await _finalize_expired(session, attempts)
    return attempts


def _my_out(base: QuizOut, quiz: Quiz, attempts: Sequence[QuizAttempt], now: datetime) -> MyQuizOut:
    state = _state(quiz, attempts, now)
    done = [a.score for a in attempts if a.score is not None]
    open_ = next((a for a in attempts if a.submitted_at is None), None)
    return MyQuizOut(
        **base.model_dump(exclude={"students_done", "students_total"}),
        state=state,
        attempts_used=len(attempts),
        best_score=max(done) if done else None,
        open_attempt_id=open_.id if open_ else None,
        can_start=state == "open",
    )


async def my_quizzes(session: AsyncSession, principal: Principal) -> list[MyQuizOut]:
    student = assert_student(principal)
    quizzes = list((await session.scalars(_my_quizzes_stmt(student.id))).all())
    outs = await _quiz_outs(session, quizzes, counters=False)
    attempts = await _my_attempts(session, student.id, [q.id for q in quizzes])
    now = _now()
    return [
        _my_out(base, q, [a for a in attempts if a.quiz_id == q.id], now)
        for base, q in zip(outs, quizzes, strict=True)
    ]


async def my_quiz(session: AsyncSession, principal: Principal, quiz_id: uuid.UUID) -> MyQuizDetail:
    student = assert_student(principal)
    quiz = await _my_quiz(session, student, quiz_id)
    base = (await _quiz_outs(session, [quiz], counters=False))[0]
    attempts = await _my_attempts(session, student.id, [quiz.id])
    out = _my_out(base, quiz, attempts, _now())
    return MyQuizDetail(**out.model_dump(), attempts=[_attempt_brief(a) for a in attempts])


async def start_attempt(
    session: AsyncSession, principal: Principal, quiz_id: uuid.UUID
) -> AttemptOut:
    student = assert_student(principal)
    quiz = await _my_quiz(session, student, quiz_id)
    attempts = await _my_attempts(session, student.id, [quiz.id])
    open_ = next((a for a in attempts if a.submitted_at is None), None)
    if open_ is not None:  # resume instead of failing
        return await _attempt_out(session, open_, reveal=False, with_results=False)
    now = _now()
    state = _state(quiz, attempts, now)
    if state == "upcoming":
        raise Conflict("QUIZ_NOT_OPEN", "The quiz has not opened yet")
    if state in ("closed", "done") and now >= quiz.closes_at:
        raise Conflict("QUIZ_CLOSED", "The quiz is closed")
    if state == "done":
        raise Conflict("NO_ATTEMPTS_LEFT", "No attempts left")
    group = await session.get(Group, quiz.group_id)
    if group is None or group.status not in OPEN_GROUP_STATUSES:
        raise Conflict("GROUP_CLOSED", "The group is finished or archived")

    questions = (await _questions(session, [quiz.id]))[quiz.id]
    order = [str(q.id) for q in questions]
    if quiz.shuffle_questions:
        random.SystemRandom().shuffle(order)
    expires = quiz.closes_at
    if quiz.time_limit_minutes:
        expires = min(expires, now + timedelta(minutes=quiz.time_limit_minutes))
    attempt = QuizAttempt(
        quiz_id=quiz.id,
        student_id=student.id,
        attempt_no=(max((a.attempt_no for a in attempts), default=0) + 1),
        started_at=now,
        expires_at=expires,
        question_order=order,
        answers={},
        max_score=sum(q.points for q in questions),
    )
    session.add(attempt)
    try:
        await session.commit()
    except IntegrityError:  # a concurrent start won; return that attempt
        await session.rollback()
        existing = await session.scalar(
            select(QuizAttempt).where(
                QuizAttempt.quiz_id == quiz.id,
                QuizAttempt.student_id == student.id,
                QuizAttempt.submitted_at.is_(None),
            )
        )
        if existing is None:
            raise
        attempt = existing
    return await _attempt_out(session, attempt, reveal=False, with_results=False)


async def _own_attempt(
    session: AsyncSession, student: User, attempt_id: uuid.UUID, *, lock: bool = False
) -> tuple[QuizAttempt, Quiz]:
    attempt = await session.get(QuizAttempt, attempt_id, with_for_update=lock)
    if attempt is None or attempt.student_id != student.id:
        raise _attempt_not_found()
    try:
        quiz = await _my_quiz(session, student, attempt.quiz_id)
    except NotFound as exc:
        raise _attempt_not_found() from exc
    return attempt, quiz


def _clean_answers(
    attempt: QuizAttempt, questions: dict[str, QuizQuestion], data: AnswersIn
) -> dict[str, Any]:
    merged = dict(attempt.answers)
    for qid_raw, answer in data.answers.items():
        qid = str(qid_raw)
        q = questions.get(qid)
        if q is None or qid not in attempt.question_order:
            raise BadRequest("INVALID_ANSWER", "Unknown question", details={"question_id": qid})
        if answer is None or answer == "" or answer == []:
            merged.pop(qid, None)
            continue
        option_ids = {o["id"] for o in q.options}
        valid = (
            (q.kind == QuestionKind.SINGLE and isinstance(answer, str) and answer in option_ids)
            or (
                q.kind == QuestionKind.MULTIPLE
                and isinstance(answer, list)
                and set(answer) <= option_ids
            )
            or (q.kind == QuestionKind.TEXT and isinstance(answer, str))
        )
        if not valid:
            raise BadRequest("INVALID_ANSWER", "Invalid answer", details={"question_id": qid})
        merged[qid] = sorted(set(answer)) if isinstance(answer, list) else answer
    return merged


async def my_attempt(
    session: AsyncSession, principal: Principal, attempt_id: uuid.UUID
) -> AttemptOut:
    student = assert_student(principal)
    attempt, quiz = await _own_attempt(session, student, attempt_id)
    await _finalize_expired(session, [attempt])
    revealed = _revealed(quiz, attempt, _now())
    return await _attempt_out(session, attempt, reveal=revealed, with_results=revealed)


async def save_answers(
    session: AsyncSession, principal: Principal, attempt_id: uuid.UUID, data: AnswersIn
) -> AttemptOut:
    student = assert_student(principal)
    attempt, _ = await _own_attempt(session, student, attempt_id, lock=True)
    if attempt.submitted_at is not None:
        raise Conflict("ATTEMPT_SUBMITTED", "The attempt is already submitted")
    if attempt.expires_at + GRACE < _now():
        await _finalize_expired(session, [attempt])
        raise Conflict("ATTEMPT_EXPIRED", "Time is up")
    questions = await _question_map(session, attempt.quiz_id)
    attempt.answers = _clean_answers(attempt, questions, data)
    await session.commit()
    return await _attempt_out(session, attempt, reveal=False, with_results=False)


async def submit_attempt(
    session: AsyncSession, principal: Principal, attempt_id: uuid.UUID, data: AnswersIn
) -> AttemptOut:
    student = assert_student(principal)
    attempt, quiz = await _own_attempt(session, student, attempt_id, lock=True)
    if attempt.submitted_at is None:
        questions = await _question_map(session, attempt.quiz_id)
        now = _now()
        if attempt.expires_at + GRACE >= now:
            attempt.answers = _clean_answers(attempt, questions, data)
            _finalize(attempt, questions, min(now, attempt.expires_at))
        else:  # too late: grade what was saved in time
            _finalize(attempt, questions, attempt.expires_at)
        await _quiz_coins(session, quiz, attempt)
        await session.commit()
    revealed = _revealed(quiz, attempt, _now())
    return await _attempt_out(session, attempt, reveal=revealed, with_results=revealed)
