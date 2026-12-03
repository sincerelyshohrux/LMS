"""Phase 5: attendance marking, date rules, statistics and the student view."""

import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import select

from app.core.db import get_sessionmaker
from app.modules.access.models import UserType
from app.modules.attendance.service import counts_of, today_tashkent
from app.modules.audit.models import AuditLog
from tests.conftest import Actors, MakeUser, bearer, login

API = "/api/v1"


@dataclass
class Setup:
    group_id: str
    ali: str  # token
    ali_id: uuid.UUID
    vali_id: uuid.UUID
    vali_member: str


async def _setup(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> Setup:
    course = await client.post(f"{API}/courses", headers=bearer(actors.admin), json={"title": "Py"})
    start = today_tashkent() - timedelta(days=20)
    group = await client.post(
        f"{API}/groups",
        headers=bearer(actors.admin),
        json={
            "name": "A-1",
            "course_id": course.json()["id"],
            "teacher_id": str(actors.teacher_user.id),
            "start_date": start.isoformat(),
        },
    )
    assert group.status_code == 201, group.text
    gid = group.json()["id"]
    members: list[str] = []
    ids: list[uuid.UUID] = []
    for name in ("ali", "vali"):
        user = await make_user(name, role="Student", user_type=UserType.STUDENT, branch_id=branch)
        r = await client.post(
            f"{API}/groups/{gid}/students",
            headers=bearer(actors.admin),
            json={"student_id": str(user.id)},
        )
        assert r.status_code == 201, r.text
        members.append(r.json()["id"])
        ids.append(user.id)
    return Setup(
        group_id=gid,
        ali=await login(client, "ali"),
        ali_id=ids[0],
        vali_id=ids[1],
        vali_member=members[1],
    )


def _marks(**by_student: str) -> dict[str, Any]:
    return {"marks": [{"student_id": sid, "status": st} for sid, st in by_student.items()]}


async def _put(
    client: AsyncClient, token: str, group_id: str, day: Any, body: dict[str, Any]
) -> Any:
    return await client.put(
        f"{API}/groups/{group_id}/attendance/{day}", headers=bearer(token), json=body
    )


def test_percent_formula() -> None:
    counts = counts_of(["present", "late", "absent", "excused", None])
    assert (counts.present, counts.late, counts.absent, counts.excused) == (1, 1, 1, 1)
    assert counts.percent == 66.7
    assert counts_of(["excused"]).percent is None


async def test_teacher_marks_today_and_date_rules(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s = await _setup(client, actors, make_user, branch)
    today = today_tashkent()
    ali, vali = str(s.ali_id), str(s.vali_id)

    day = await client.get(
        f"{API}/groups/{s.group_id}/attendance/{today}", headers=bearer(actors.teacher)
    )
    assert day.status_code == 200
    body = day.json()
    assert body["can_edit"] and not body["session_exists"]
    assert {r["student"]["id"] for r in body["rows"]} == {ali, vali}
    assert all(r["status"] is None for r in body["rows"])

    r = await _put(client, actors.teacher, s.group_id, today, _marks(**{ali: "present"}))
    assert r.status_code == 200, r.text
    # Same-day edits are allowed and only touch the given students.
    r = await _put(
        client, actors.teacher, s.group_id, today, _marks(**{ali: "late", vali: "absent"})
    )
    rows = {row["student"]["id"]: row["status"] for row in r.json()["rows"]}
    assert rows == {ali: "late", vali: "absent"} and r.json()["session_exists"]

    async with get_sessionmaker()() as session:
        logs = (
            await session.scalars(select(AuditLog).where(AuditLog.action == "attendance.mark"))
        ).all()
    assert len(logs) == 2
    assert logs[-1].changes is not None
    assert logs[-1].changes["marks"][ali] == {"from": "present", "to": "late"}

    future = await _put(
        client, actors.teacher, s.group_id, today + timedelta(days=1), _marks(**{ali: "present"})
    )
    assert future.status_code == 400 and future.json()["error"]["code"] == "DATE_IN_FUTURE"

    before = await _put(
        client, actors.admin, s.group_id, today - timedelta(days=30), _marks(**{ali: "present"})
    )
    assert before.json()["error"]["code"] == "DATE_BEFORE_START"

    # Past days: teachers are read-only, administrators (attendance.edit_past) may edit.
    yesterday = today - timedelta(days=1)
    past = await _put(client, actors.teacher, s.group_id, yesterday, _marks(**{ali: "present"}))
    assert past.status_code == 403 and past.json()["error"]["code"] == "EDIT_PAST_FORBIDDEN"
    view = await client.get(
        f"{API}/groups/{s.group_id}/attendance/{yesterday}", headers=bearer(actors.teacher)
    )
    assert view.json()["locked_reason"] == "EDIT_PAST_FORBIDDEN"
    r = await _put(client, actors.admin, s.group_id, yesterday, _marks(**{ali: "excused"}))
    assert r.status_code == 200, r.text

    stranger = await make_user("x", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    bad = await _put(
        client, actors.teacher, s.group_id, today, _marks(**{str(stranger.id): "present"})
    )
    assert bad.json()["error"]["code"] == "STUDENT_NOT_IN_GROUP"

    dup = await _put(
        client,
        actors.teacher,
        s.group_id,
        today,
        {"marks": [{"student_id": ali, "status": "present"}] * 2},
    )
    assert dup.status_code == 422

    # Students cannot mark.
    assert (
        await _put(client, s.ali, s.group_id, today, _marks(**{ali: "present"}))
    ).status_code == 403


async def test_matrix_statistics_and_student_view(
    client: AsyncClient,
    actors: Actors,
    make_user: MakeUser,
    branch: uuid.UUID,
    other_branch: uuid.UUID,
) -> None:
    s = await _setup(client, actors, make_user, branch)
    today = today_tashkent()
    ali, vali = str(s.ali_id), str(s.vali_id)
    plan = [
        (today - timedelta(days=3), {ali: "present", vali: "absent"}),
        (today - timedelta(days=2), {ali: "late", vali: "excused"}),
        (today - timedelta(days=1), {ali: "absent"}),
    ]
    for day, marks in plan:
        r = await _put(client, actors.admin, s.group_id, day, _marks(**marks))
        assert r.status_code == 200, r.text

    matrix = await client.get(
        f"{API}/groups/{s.group_id}/attendance", headers=bearer(actors.teacher)
    )
    data = matrix.json()
    assert data["sessions"] == [d.isoformat() for d, _ in plan]
    rows = {row["student"]["id"]: row for row in data["students"]}
    assert rows[ali]["marks"] == ["present", "late", "absent"]
    assert rows[ali]["counts"]["percent"] == 66.7
    assert rows[vali]["marks"] == ["absent", "excused", None]
    assert rows[vali]["counts"]["percent"] == 0

    ranged = await client.get(
        f"{API}/groups/{s.group_id}/attendance",
        headers=bearer(actors.teacher),
        params={"date_from": plan[1][0].isoformat()},
    )
    assert len(ranged.json()["sessions"]) == 2

    # A student who left keeps their history in the matrix and day view.
    await client.patch(
        f"{API}/groups/{s.group_id}/students/{s.vali_member}",
        headers=bearer(actors.admin),
        json={"status": "left"},
    )
    data = (
        await client.get(f"{API}/groups/{s.group_id}/attendance", headers=bearer(actors.teacher))
    ).json()
    left = next(r for r in data["students"] if r["student"]["id"] == vali)
    assert left["membership_status"] == "left"
    day = (
        await client.get(
            f"{API}/groups/{s.group_id}/attendance/{today}", headers=bearer(actors.teacher)
        )
    ).json()
    assert {r["student"]["id"] for r in day["rows"]} == {ali}

    mine = await client.get(f"{API}/me/attendance", headers=bearer(s.ali))
    assert mine.status_code == 200
    [entry] = mine.json()
    assert entry["group"]["id"] == s.group_id
    assert entry["counts"]["percent"] == 66.7
    assert [m["status"] for m in entry["marks"]] == ["absent", "late", "present"]

    # Staff cannot use the cabinet; out-of-scope staff get 404 for the group.
    assert (
        await client.get(f"{API}/me/attendance", headers=bearer(actors.teacher))
    ).status_code == 403
    await make_user("teacher2", role="Teacher", user_type=UserType.STAFF, branch_id=other_branch)
    other = await login(client, "teacher2")
    assert (
        await client.get(f"{API}/groups/{s.group_id}/attendance", headers=bearer(other))
    ).status_code == 404
