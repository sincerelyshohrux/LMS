"""Phase 8: quizzes - drafting, publishing, timed attempts, auto-grading and visibility."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import update

from app.core.db import get_sessionmaker
from app.modules.access.models import UserType
from app.modules.quizzes.models import Quiz, QuizAttempt
from tests.conftest import Actors, MakeUser, bearer, login
from tests.test_assignments import Setup, _setup

API = "/api/v1"

QUESTIONS = [
    {
        "kind": "single",
        "prompt": "2 + 2 = ?",
        "points": 2,
        "options": [{"text": "3"}, {"text": "4", "correct": True}, {"text": "5"}],
    },
    {
        "kind": "multiple",
        "prompt": "Juft sonlar",
        "points": 3,
        "options": [
            {"text": "2", "correct": True},
            {"text": "3"},
            {"text": "4", "correct": True},
        ],
    },
    {"kind": "text", "prompt": "Python yaratuvchisi?", "accepted_answers": ["Guido van Rossum"]},
]


def _at(**delta: float) -> str:
    return (datetime.now(UTC) + timedelta(**delta)).isoformat()


async def _quiz(
    client: AsyncClient, token: str, group_id: str, *, publish: bool = True, **settings: Any
) -> dict[str, Any]:
    body = {"title": "1-test", "closes_at": _at(days=2)} | settings
    r = await client.post(f"{API}/groups/{group_id}/quizzes", headers=bearer(token), json=body)
    assert r.status_code == 201, r.text
    quiz = r.json()
    r = await client.put(
        f"{API}/quizzes/{quiz['id']}/questions",
        headers=bearer(token),
        json={"questions": QUESTIONS},
    )
    assert r.status_code == 200, r.text
    quiz = r.json()
    if publish:
        r = await client.post(f"{API}/quizzes/{quiz['id']}/publish", headers=bearer(token))
        assert r.status_code == 200, r.text
        quiz = r.json()
    return quiz


def _correct(quiz: dict[str, Any]) -> dict[str, Any]:
    single, multiple, _ = quiz["questions"]
    return {
        single["id"]: next(o["id"] for o in single["options"] if o["correct"]),
        multiple["id"]: [o["id"] for o in multiple["options"] if o["correct"]],
    }


async def test_quiz_lifecycle_and_grading(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s: Setup = await _setup(client, actors, make_user, branch)
    teacher = actors.teacher

    # Validation of questions.
    draft = await _quiz(client, teacher, s.group_id, publish=False, reveal="immediately")
    assert draft["status"] == "draft" and draft["max_score"] == 6
    bad = await client.put(
        f"{API}/quizzes/{draft['id']}/questions",
        headers=bearer(teacher),
        json={"questions": [{"kind": "single", "prompt": "?", "options": [{"text": "a"}]}]},
    )
    assert bad.status_code == 422
    # Students do not see drafts.
    assert (await client.get(f"{API}/me/quizzes", headers=bearer(s.student))).json() == []

    quiz = (
        await client.post(f"{API}/quizzes/{draft['id']}/publish", headers=bearer(teacher))
    ).json()
    assert quiz["status"] == "published"
    locked = await client.put(
        f"{API}/quizzes/{quiz['id']}/questions", headers=bearer(teacher), json={"questions": []}
    )
    assert locked.json()["error"]["code"] == "QUIZ_PUBLISHED"

    [mine] = (await client.get(f"{API}/me/quizzes", headers=bearer(s.student))).json()
    assert mine["state"] == "open" and mine["can_start"] and mine["max_score"] == 6

    started = await client.post(
        f"{API}/me/quizzes/{quiz['id']}/attempts", headers=bearer(s.student)
    )
    assert started.status_code == 201, started.text
    attempt = started.json()
    # Correct answers are hidden while taking the quiz.
    assert all(o["correct"] is None for q in attempt["questions"] for o in q["options"])
    assert attempt["questions"][2]["accepted_answers"] is None
    # Starting again resumes the same attempt.
    again = await client.post(f"{API}/me/quizzes/{quiz['id']}/attempts", headers=bearer(s.student))
    assert again.json()["id"] == attempt["id"]

    url = f"{API}/me/quiz-attempts/{attempt['id']}"
    answers = _correct(quiz)
    saved = await client.put(f"{url}/answers", headers=bearer(s.student), json={"answers": answers})
    assert saved.status_code == 200 and saved.json()["answers"] == {
        k: sorted(v) if isinstance(v, list) else v for k, v in answers.items()
    }
    invalid = await client.put(
        f"{url}/answers",
        headers=bearer(s.student),
        json={"answers": {quiz["questions"][0]["id"]: "nope"}},
    )
    assert invalid.json()["error"]["code"] == "INVALID_ANSWER"

    text_q = quiz["questions"][2]["id"]
    done = await client.post(
        f"{url}/submit",
        headers=bearer(s.student),
        json={"answers": {text_q: "  guido VAN rossum "}},
    )
    result = done.json()
    assert result["score"] == 6 and result["submitted_at"] is not None
    # reveal="immediately": results and correct answers right after submitting.
    assert [r["correct"] for r in result["results"]] == [True, True, True]
    assert result["questions"][2]["accepted_answers"] == ["Guido van Rossum"]
    late_save = await client.put(f"{url}/answers", headers=bearer(s.student), json={"answers": {}})
    assert late_save.json()["error"]["code"] == "ATTEMPT_SUBMITTED"

    # One attempt by default.
    no_more = await client.post(
        f"{API}/me/quizzes/{quiz['id']}/attempts", headers=bearer(s.student)
    )
    assert no_more.json()["error"]["code"] == "NO_ATTEMPTS_LEFT"
    [mine] = (await client.get(f"{API}/me/quizzes", headers=bearer(s.student))).json()
    assert mine["state"] == "done" and mine["best_score"] == 6

    # Staff results and the attempt in detail.
    rows = (await client.get(f"{API}/quizzes/{quiz['id']}/results", headers=bearer(teacher))).json()
    [row] = rows
    assert row["attempts"] == 1 and row["best_score"] == 6 and not row["in_progress"]
    detail = await client.get(
        f"{API}/quiz-attempts/{row['best_attempt_id']}", headers=bearer(teacher)
    )
    assert detail.json()["results"][2]["answer"] == "  guido VAN rossum "

    # Taken quizzes cannot be unpublished or deleted.
    assert (
        await client.post(f"{API}/quizzes/{quiz['id']}/unpublish", headers=bearer(teacher))
    ).json()["error"]["code"] == "QUIZ_HAS_ATTEMPTS"
    assert (await client.delete(f"{API}/quizzes/{quiz['id']}", headers=bearer(teacher))).json()[
        "error"
    ]["code"] == "QUIZ_HAS_ATTEMPTS"
    # Students cannot use staff endpoints.
    assert (
        await client.get(f"{API}/quizzes/{quiz['id']}", headers=bearer(s.student))
    ).status_code == 403


async def test_partial_credit_expiry_and_reveal(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s = await _setup(client, actors, make_user, branch)
    quiz = await _quiz(client, actors.teacher, s.group_id, time_limit_minutes=10, max_attempts=2)
    start = f"{API}/me/quizzes/{quiz['id']}/attempts"
    first = (await client.post(start, headers=bearer(s.student))).json()
    single, multiple, _ = quiz["questions"]
    wrong_multi = [multiple["options"][0]["id"]]  # only one of the two correct options
    correct_single = next(o["id"] for o in single["options"] if o["correct"])
    await client.put(
        f"{API}/me/quiz-attempts/{first['id']}/answers",
        headers=bearer(s.student),
        json={"answers": {single["id"]: correct_single, multiple["id"]: wrong_multi}},
    )
    # Time runs out: the saved answers are graded when the attempt is next read.
    async with get_sessionmaker()() as session:
        await session.execute(
            update(QuizAttempt)
            .where(QuizAttempt.id == uuid.UUID(first["id"]))
            .values(expires_at=datetime.now(UTC) - timedelta(minutes=5))
        )
        await session.commit()
    expired = await client.put(
        f"{API}/me/quiz-attempts/{first['id']}/answers",
        headers=bearer(s.student),
        json={"answers": {}},
    )
    assert expired.json()["error"]["code"] == "ATTEMPT_EXPIRED"
    graded = (
        await client.get(f"{API}/me/quiz-attempts/{first['id']}", headers=bearer(s.student))
    ).json()
    assert graded["score"] == 2  # all-or-nothing on multiple choice
    # reveal="after_close": no answers before the quiz closes.
    assert graded["results"] is None
    assert all(o["correct"] is None for q in graded["questions"] for o in q["options"])

    second = await client.post(start, headers=bearer(s.student))
    assert second.json()["attempt_no"] == 2
    expires = datetime.fromisoformat(second.json()["expires_at"])
    assert timedelta(minutes=9) < expires - datetime.now(UTC) <= timedelta(minutes=10)
    await client.post(
        f"{API}/me/quiz-attempts/{second.json()['id']}/submit",
        headers=bearer(s.student),
        json={"answers": {}},
    )
    detail = (await client.get(f"{API}/me/quizzes/{quiz['id']}", headers=bearer(s.student))).json()
    assert detail["best_score"] == 2 and detail["attempts_used"] == 2 and detail["state"] == "done"

    # After closing, answers are revealed.
    async with get_sessionmaker()() as session:
        await session.execute(
            update(Quiz)
            .where(Quiz.id == uuid.UUID(quiz["id"]))
            .values(closes_at=datetime.now(UTC) - timedelta(minutes=1))
        )
        await session.commit()
    revealed = (
        await client.get(f"{API}/me/quiz-attempts/{first['id']}", headers=bearer(s.student))
    ).json()
    assert [r["correct"] for r in revealed["results"]] == [True, False, False]


async def test_quiz_windows_and_scope(
    client: AsyncClient,
    actors: Actors,
    make_user: MakeUser,
    branch: uuid.UUID,
    other_branch: uuid.UUID,
) -> None:
    s = await _setup(client, actors, make_user, branch)
    upcoming = await _quiz(client, actors.teacher, s.group_id, opens_at=_at(hours=1))
    r = await client.post(f"{API}/me/quizzes/{upcoming['id']}/attempts", headers=bearer(s.student))
    assert r.json()["error"]["code"] == "QUIZ_NOT_OPEN"

    empty = await client.post(
        f"{API}/groups/{s.group_id}/quizzes",
        headers=bearer(actors.teacher),
        json={"title": "Bo'sh", "closes_at": _at(days=1)},
    )
    no_questions = await client.post(
        f"{API}/quizzes/{empty.json()['id']}/publish", headers=bearer(actors.teacher)
    )
    assert no_questions.json()["error"]["code"] == "QUIZ_EMPTY"
    assert (
        await client.delete(f"{API}/quizzes/{empty.json()['id']}", headers=bearer(actors.teacher))
    ).status_code == 204

    await make_user("teacher2", role="Teacher", user_type=UserType.STAFF, branch_id=other_branch)
    other = await login(client, "teacher2")
    assert (
        await client.get(f"{API}/quizzes/{upcoming['id']}", headers=bearer(other))
    ).status_code == 404
    assert (
        await client.get(f"{API}/groups/{s.group_id}/quizzes", headers=bearer(other))
    ).status_code == 404
