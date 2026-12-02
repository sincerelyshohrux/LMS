"""Phase 4: assignments, versioned submissions, grading, return for rework and access."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import update

from app.core.db import get_sessionmaker
from app.modules.access.models import UserType
from app.modules.assignments.models import Assignment
from tests.conftest import Actors, MakeUser, bearer, login
from tests.test_media import PDF, _complete, _upload

API = "/api/v1"


def _deadline(days: float = 3) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).isoformat()


@dataclass
class Setup:
    group_id: str
    course_id: str
    lesson_id: str
    student: str  # token
    student_id: uuid.UUID
    member_id: str


async def _setup(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> Setup:
    course = await client.post(f"{API}/courses", headers=bearer(actors.admin), json={"title": "Py"})
    detail = await client.post(
        f"{API}/courses/{course.json()['id']}/modules",
        headers=bearer(actors.admin),
        json={"title": "M"},
    )
    lesson = await client.post(
        f"{API}/modules/{detail.json()['modules'][0]['id']}/lessons",
        headers=bearer(actors.admin),
        json={"title": "Dars 1"},
    )
    group = await client.post(
        f"{API}/groups",
        headers=bearer(actors.admin),
        json={
            "name": "A-1",
            "course_id": course.json()["id"],
            "teacher_id": str(actors.teacher_user.id),
            "start_date": "2026-11-02",
        },
    )
    assert group.status_code == 201, group.text
    student = await make_user("ali", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    member = await client.post(
        f"{API}/groups/{group.json()['id']}/students",
        headers=bearer(actors.admin),
        json={"student_id": str(student.id)},
    )
    return Setup(
        group_id=group.json()["id"],
        course_id=course.json()["id"],
        lesson_id=lesson.json()["id"],
        student=await login(client, "ali"),
        student_id=student.id,
        member_id=member.json()["id"],
    )


async def _assignment(
    client: AsyncClient, token: str, group_id: str, **overrides: Any
) -> dict[str, Any]:
    body = {
        "title": "Uy vazifasi",
        "description": "Yeching",
        "deadline": _deadline(),
        "max_score": 10,
        "submission_type": "text",
    } | overrides
    r = await client.post(f"{API}/groups/{group_id}/assignments", headers=bearer(token), json=body)
    assert r.status_code == 201, r.text
    data: dict[str, Any] = r.json()
    return data


async def _submit(client: AsyncClient, token: str, assignment_id: str, **body: Any) -> Any:
    return await client.post(
        f"{API}/me/assignments/{assignment_id}/submissions", headers=bearer(token), json=body
    )


async def _set_deadline(assignment_id: str, when: datetime) -> None:
    async with get_sessionmaker()() as session:
        await session.execute(
            update(Assignment)
            .where(Assignment.id == uuid.UUID(assignment_id))
            .values(deadline=when)
        )
        await session.commit()


async def test_assignment_management_and_scope(
    client: AsyncClient,
    actors: Actors,
    make_user: MakeUser,
    branch: uuid.UUID,
    other_branch: uuid.UUID,
) -> None:
    s = await _setup(client, actors, make_user, branch)
    url = f"{API}/groups/{s.group_id}/assignments"

    past = await client.post(
        url,
        headers=bearer(actors.teacher),
        json={"title": "X1", "deadline": _deadline(-1), "max_score": 5, "submission_type": "text"},
    )
    assert past.json()["error"]["code"] == "DEADLINE_IN_PAST"
    foreign = await client.post(
        url,
        headers=bearer(actors.teacher),
        json={
            "title": "X1",
            "deadline": _deadline(),
            "max_score": 5,
            "submission_type": "text",
            "lesson_id": str(uuid.uuid4()),
        },
    )
    assert foreign.json()["error"]["code"] == "LESSON_NOT_IN_COURSE"

    attachment = await _upload(
        client,
        actors.teacher,
        PDF,
        name="shart.pdf",
        mime="application/pdf",
        purpose="assignment_attachment",
    )
    assert (await _complete(client, actors.teacher, attachment)).status_code == 200
    created = await _assignment(
        client,
        actors.teacher,
        s.group_id,
        lesson_id=s.lesson_id,
        attachment_ids=[attachment["media"]["id"]],
    )
    assert created["lesson"]["title"] == "Dars 1"
    assert [a["original_name"] for a in created["attachments"]] == ["shart.pdf"]
    assert created["students_total"] == 1

    # Other teachers (own_groups) and other branches do not see it.
    await make_user("teacher2", role="Teacher", user_type=UserType.STAFF, branch_id=branch)
    await make_user(
        "admin3", role="Administrator", user_type=UserType.STAFF, branch_id=other_branch
    )
    for name in ("teacher2", "admin3"):
        token = await login(client, name)
        got = await client.get(f"{API}/assignments/{created['id']}", headers=bearer(token))
        assert got.status_code == 404
        signed = await client.get(
            f"{API}/media/{attachment['media']['id']}/url", headers=bearer(token)
        )
        assert signed.status_code == 404

    # Students of the group see it and its attachment; students cannot upload staff files.
    mine = await client.get(f"{API}/me/assignments", headers=bearer(s.student))
    assert [a["id"] for a in mine.json()] == [created["id"]]
    assert mine.json()[0]["state"] == "not_submitted" and mine.json()[0]["can_submit"]
    file_url = f"{API}/media/{attachment['media']['id']}/url"
    assert (await client.get(file_url, headers=bearer(s.student))).status_code == 200
    denied = await client.post(
        f"{API}/media/uploads",
        headers=bearer(s.student),
        json={
            "filename": "a.pdf",
            "mime_type": "application/pdf",
            "size": 5,
            "purpose": "assignment_attachment",
        },
    )
    assert denied.status_code == 403

    edited = await client.patch(
        f"{API}/assignments/{created['id']}",
        headers=bearer(actors.teacher),
        json={"title": "Yangi nom", "attachment_ids": [], "clear_lesson": True},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["attachments"] == [] and edited.json()["lesson"] is None
    assert (await client.get(file_url, headers=bearer(s.student))).status_code == 404

    deleted = await client.delete(
        f"{API}/assignments/{created['id']}", headers=bearer(actors.teacher)
    )
    assert deleted.status_code == 204


async def test_versions_return_grade_and_locks(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s = await _setup(client, actors, make_user, branch)
    a = await _assignment(client, actors.teacher, s.group_id)

    assert (await _submit(client, s.student, a["id"])).json()["error"]["code"] == "TEXT_REQUIRED"
    v1 = await _submit(client, s.student, a["id"], text="Birinchi javob")
    assert v1.status_code == 201, v1.text
    # Not graded yet and before the deadline: a new version is allowed.
    v2 = await _submit(client, s.student, a["id"], text="Tuzatilgan javob")
    detail = v2.json()
    assert [x["version"] for x in detail["submissions"]] == [2, 1]
    first_id = detail["submissions"][1]["id"]
    second_id = detail["submissions"][0]["id"]

    pending = await client.get(f"{API}/submissions/pending", headers=bearer(actors.teacher))
    assert pending.json()["total"] == 1
    assert pending.json()["items"][0]["submission"]["id"] == second_id

    old = await client.post(
        f"{API}/submissions/{first_id}/grade", headers=bearer(actors.teacher), json={"score": 5}
    )
    assert old.json()["error"]["code"] == "NOT_LATEST_VERSION"
    blank = await client.post(
        f"{API}/submissions/{second_id}/return",
        headers=bearer(actors.teacher),
        json={"feedback": " "},
    )
    assert blank.status_code == 422
    returned = await client.post(
        f"{API}/submissions/{second_id}/return",
        headers=bearer(actors.teacher),
        json={"feedback": "Misollarni ko'paytiring"},
    )
    assert returned.json()["status"] == "returned"
    assert (await client.get(f"{API}/submissions/pending", headers=bearer(actors.teacher))).json()[
        "total"
    ] == 0

    v3 = await _submit(client, s.student, a["id"], text="Uchinchi")
    third_id = v3.json()["submissions"][0]["id"]
    too_high = await client.post(
        f"{API}/submissions/{third_id}/grade", headers=bearer(actors.teacher), json={"score": 11}
    )
    assert too_high.json()["error"]["code"] == "SCORE_TOO_HIGH"
    graded = await client.post(
        f"{API}/submissions/{third_id}/grade",
        headers=bearer(actors.teacher),
        json={"score": 8, "feedback": "Yaxshi"},
    )
    assert graded.status_code == 200
    assert graded.json()["graded_by"]["id"] == str(actors.teacher_user.id)

    after = await _submit(client, s.student, a["id"], text="Yana")
    assert after.json()["error"]["code"] == "ALREADY_GRADED"
    mine = (await client.get(f"{API}/me/assignments/{a['id']}", headers=bearer(s.student))).json()
    assert mine["state"] == "graded" and mine["score"] == 8
    assert not mine["can_submit"] and mine["blocked_reason"] == "ALREADY_GRADED"
    back = await client.post(
        f"{API}/submissions/{third_id}/return",
        headers=bearer(actors.teacher),
        json={"feedback": "x"},
    )
    assert back.json()["error"]["code"] == "ALREADY_GRADED"

    # Teachers see the table and the full history.
    rows = (
        await client.get(f"{API}/assignments/{a['id']}/submissions", headers=bearer(actors.teacher))
    ).json()
    assert rows[0]["state"] == "graded" and rows[0]["versions"] == 3
    history = await client.get(
        f"{API}/assignments/{a['id']}/students/{s.student_id}/submissions",
        headers=bearer(actors.teacher),
    )
    assert [x["status"] for x in history.json()] == ["graded", "returned", "submitted"]

    url = f"{API}/assignments/{a['id']}"
    lower = await client.patch(url, headers=bearer(actors.teacher), json={"max_score": 5})
    assert lower.json()["error"]["code"] == "MAX_SCORE_BELOW_GRADES"
    retype = await client.patch(
        url, headers=bearer(actors.teacher), json={"submission_type": "link"}
    )
    assert retype.json()["error"]["code"] == "SUBMISSIONS_EXIST"
    assert (await client.delete(url, headers=bearer(actors.teacher))).json()["error"][
        "code"
    ] == "SUBMISSIONS_EXIST"


async def test_deadlines_late_work_and_rework(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s = await _setup(client, actors, make_user, branch)
    strict = await _assignment(client, actors.teacher, s.group_id, submission_type="link")
    late_ok = await _assignment(
        client, actors.teacher, s.group_id, submission_type="link", allow_late=True
    )
    bad = await _submit(client, s.student, strict["id"], link="ftp://x")
    assert bad.status_code == 422

    first = await _submit(client, s.student, strict["id"], link="https://github.com/ali/fizz")
    submission_id = first.json()["submissions"][0]["id"]
    past = datetime.now(UTC) - timedelta(hours=1)
    await _set_deadline(strict["id"], past)
    await _set_deadline(late_ok["id"], past)

    closed = await _submit(client, s.student, strict["id"], link="https://github.com/ali/v2")
    assert closed.status_code == 409 and closed.json()["error"]["code"] == "DEADLINE_PASSED"
    late = await _submit(client, s.student, late_ok["id"], link="https://github.com/ali/late")
    assert late.status_code == 201 and late.json()["submissions"][0]["is_late"] is True

    # Rework the teacher asked for is accepted after the deadline too.
    await client.post(
        f"{API}/submissions/{submission_id}/return",
        headers=bearer(actors.teacher),
        json={"feedback": "README qo'shing"},
    )
    rework = await _submit(client, s.student, strict["id"], link="https://github.com/ali/v2")
    assert rework.status_code == 201
    assert rework.json()["submissions"][0]["version"] == 2


async def test_file_submissions_and_privacy(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s = await _setup(client, actors, make_user, branch)
    a = await _assignment(client, actors.teacher, s.group_id, submission_type="file")
    assert (await _submit(client, s.student, a["id"], text="x")).json()["error"][
        "code"
    ] == "FILES_REQUIRED"

    work = await _upload(
        client, s.student, PDF, name="javob.pdf", mime="application/pdf", purpose="submission_file"
    )
    assert (await _complete(client, s.student, work)).status_code == 200
    file_id = work["media"]["id"]

    # A classmate cannot attach or open someone else's file.
    classmate = await make_user(
        "vali", role="Student", user_type=UserType.STUDENT, branch_id=branch
    )
    await client.post(
        f"{API}/groups/{s.group_id}/students",
        headers=bearer(actors.admin),
        json={"student_id": str(classmate.id)},
    )
    vali = await login(client, "vali")
    stolen = await _submit(client, vali, a["id"], file_ids=[file_id])
    assert stolen.json()["error"]["code"] == "FILE_INVALID"

    done = await _submit(client, s.student, a["id"], file_ids=[file_id], text="Izoh")
    assert done.status_code == 201, done.text
    assert done.json()["submissions"][0]["files"][0]["id"] == file_id

    file_url = f"{API}/media/{file_id}/url"
    assert (await client.get(file_url, headers=bearer(actors.teacher))).status_code == 200
    assert (await client.get(file_url, headers=bearer(s.student))).status_code == 200
    assert (await client.get(file_url, headers=bearer(vali))).status_code == 404

    # Frozen members lose access to the group's assignments.
    await client.patch(
        f"{API}/groups/{s.group_id}/students/{s.member_id}",
        headers=bearer(actors.admin),
        json={"status": "frozen"},
    )
    assert (
        await client.get(f"{API}/me/assignments/{a['id']}", headers=bearer(s.student))
    ).status_code == 404
    assert (await client.get(f"{API}/me/assignments", headers=bearer(s.student))).json() == []
