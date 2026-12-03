"""Phase 6: owner dashboard KPIs (SPEC FIX-33) and their data scope."""

import uuid
from datetime import UTC, datetime, time, timedelta

from httpx import AsyncClient

from app.core.db import get_sessionmaker
from app.modules.academics.schedule import TASHKENT
from app.modules.access.models import UserType
from app.modules.attendance.models import AttendanceMark, AttendanceSession
from app.modules.attendance.service import today_tashkent
from tests.conftest import Actors, MakeUser, bearer, login
from tests.test_assignments import _assignment, _set_deadline, _submit

API = "/api/v1"


async def _group(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> dict:
    admin = bearer(actors.admin)
    course = (await client.post(f"{API}/courses", headers=admin, json={"title": "Py"})).json()
    module = (
        await client.post(
            f"{API}/courses/{course['id']}/modules", headers=admin, json={"title": "M"}
        )
    ).json()["modules"][0]
    lessons = [
        (
            await client.post(
                f"{API}/modules/{module['id']}/lessons", headers=admin, json={"title": f"Dars {i}"}
            )
        ).json()
        for i in range(3)
    ]
    group = await client.post(
        f"{API}/groups",
        headers=admin,
        json={
            "name": "K-1",
            "course_id": course["id"],
            "teacher_id": str(actors.teacher_user.id),
            # A lesson every day, so the expected numbers do not depend on the weekday.
            "schedule": [
                {"weekday": d, "start_time": "09:00", "duration_minutes": 60} for d in range(1, 8)
            ],
            "start_date": (today_tashkent() - timedelta(days=10)).isoformat(),
        },
    )
    assert group.status_code == 201, group.text
    gid = group.json()["id"]
    r = await client.patch(f"{API}/groups/{gid}", headers=admin, json={"status": "active"})
    assert r.status_code == 200, r.text
    students = []
    for name in ("ali", "vali"):
        user = await make_user(name, role="Student", user_type=UserType.STUDENT, branch_id=branch)
        await client.post(
            f"{API}/groups/{gid}/students", headers=admin, json={"student_id": str(user.id)}
        )
        students.append(user)
    r = await client.post(
        f"{API}/groups/{gid}/releases",
        headers=bearer(actors.teacher),
        json={"lesson_id": lessons[0]["id"]},
    )
    assert r.status_code in (200, 201), r.text
    return {"id": gid, "students": students}


async def test_overview_and_teacher_kpis(
    client: AsyncClient,
    actors: Actors,
    make_user: MakeUser,
    branch: uuid.UUID,
    other_branch: uuid.UUID,
) -> None:
    g = await _group(client, actors, make_user, branch)
    ali, vali = g["students"]
    ali_token = await login(client, "ali")

    # Attendance taken on its own day two days ago (on time) with one present, one absent.
    day = today_tashkent() - timedelta(days=2)
    async with get_sessionmaker()() as session:
        att = AttendanceSession(
            group_id=uuid.UUID(g["id"]),
            session_date=day,
            created_by=actors.teacher_user.id,
            created_at=datetime.combine(day, time(9, 30), TASHKENT),
        )
        session.add(att)
        await session.flush()
        session.add_all(
            [
                AttendanceMark(session_id=att.id, student_id=ali.id, status="present"),
                AttendanceMark(session_id=att.id, student_id=vali.id, status="absent"),
            ]
        )
        await session.commit()

    # One assignment past its deadline: Ali submitted and was graded; vali did nothing.
    done = await _assignment(client, actors.teacher, g["id"], title="Birinchi")
    sub = (await _submit(client, ali_token, done["id"], text="javob")).json()
    graded = await client.post(
        f"{API}/submissions/{sub['submissions'][0]['id']}/grade",
        headers=bearer(actors.teacher),
        json={"score": 8},
    )
    assert graded.status_code == 200, graded.text
    await _set_deadline(done["id"], datetime.now(UTC) - timedelta(hours=1))
    # A second assignment still open, with an ungraded submission.
    waiting = await _assignment(client, actors.teacher, g["id"], title="Ikkinchi")
    await _submit(client, ali_token, waiting["id"], text="javob")

    overview = await client.get(f"{API}/dashboard/overview", headers=bearer(actors.admin))
    assert overview.status_code == 200, overview.text
    data = overview.json()
    assert data["active_students"] == 2 and data["active_groups"] == 1
    assert data["assignment_completion"] == {"numerator": 1, "denominator": 2, "percent": 50.0}
    assert data["attendance"] == {"numerator": 1, "denominator": 2, "percent": 50.0}

    teachers = await client.get(f"{API}/dashboard/teachers", headers=bearer(actors.admin))
    [kpi] = teachers.json()
    assert kpi["teacher_id"] == str(actors.teacher_user.id)
    assert kpi["active_groups"] == 1
    assert kpi["reviews"] == 1 and kpi["avg_review_hours"] is not None
    assert kpi["ungraded"] == 1
    # Ten scheduled days before today, one of them marked on the same day.
    assert kpi["attendance_on_time"] == {"numerator": 1, "denominator": 10, "percent": 10.0}
    assert kpi["releases_vs_plan"] == {"numerator": 1, "denominator": 3, "percent": 33.3}

    # Scope: teachers have no dashboard; another branch sees nothing of this one.
    assert (
        await client.get(f"{API}/dashboard/overview", headers=bearer(actors.teacher))
    ).status_code == 403
    await make_user(
        "admin2", role="Administrator", user_type=UserType.STAFF, branch_id=other_branch
    )
    other = bearer(await login(client, "admin2"))
    assert (await client.get(f"{API}/dashboard/overview", headers=other)).json()[
        "active_groups"
    ] == 0
    assert (await client.get(f"{API}/dashboard/teachers", headers=other)).json() == []
    # A branch-scoped admin cannot widen the scope with branch_id.
    widened = await client.get(
        f"{API}/dashboard/overview", headers=other, params={"branch_id": str(branch)}
    )
    assert widened.json()["active_groups"] == 0

    owner = bearer(actors.owner)
    assert (await client.get(f"{API}/dashboard/overview", headers=owner)).json()[
        "active_groups"
    ] == 1
    narrowed = await client.get(
        f"{API}/dashboard/overview", headers=owner, params={"branch_id": str(other_branch)}
    )
    assert narrowed.json()["active_groups"] == 0 and narrowed.json()["active_students"] == 0
