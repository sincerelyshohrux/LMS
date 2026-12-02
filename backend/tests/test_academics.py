"""Phase 2: courses, groups, membership, lesson releases, progress and group-level scope."""

import uuid
from datetime import date, datetime
from typing import Any

from httpx import AsyncClient

from app.modules.academics.schedule import TASHKENT, sessions_held
from app.modules.access.models import UserType
from tests.conftest import Actors, MakeUser, bearer, login

API = "/api/v1"


async def _course_with_lessons(client: AsyncClient, token: str, lessons: int = 3) -> dict[str, Any]:
    course = await client.post(
        f"{API}/courses",
        headers=bearer(token),
        json={"title": "Python Backend", "duration_months": 6},
    )
    assert course.status_code == 201, course.text
    detail = await client.post(
        f"{API}/courses/{course.json()['id']}/modules",
        headers=bearer(token),
        json={"title": "Asoslar"},
    )
    module_id = detail.json()["modules"][0]["id"]
    for i in range(lessons):
        r = await client.post(
            f"{API}/modules/{module_id}/lessons",
            headers=bearer(token),
            json={"title": f"Dars {i + 1}", "content": f"# Dars {i + 1}"},
        )
        assert r.status_code == 201, r.text
    full = await client.get(f"{API}/courses/{course.json()['id']}", headers=bearer(token))
    data: dict[str, Any] = full.json()
    return data


async def _group(
    client: AsyncClient, token: str, course_id: str, teacher_id: uuid.UUID, name: str = "PY-12"
) -> dict[str, Any]:
    r = await client.post(
        f"{API}/groups",
        headers=bearer(token),
        json={
            "name": name,
            "course_id": course_id,
            "teacher_id": str(teacher_id),
            "schedule": [
                {"weekday": 1, "start_time": "14:00", "duration_minutes": 90},
                {"weekday": 3, "start_time": "14:00", "duration_minutes": 90},
            ],
            "start_date": "2026-11-02",
        },
    )
    assert r.status_code == 201, r.text
    data: dict[str, Any] = r.json()
    return data


def _lesson_ids(course: dict[str, Any]) -> list[str]:
    return [lesson["id"] for m in course["modules"] for lesson in m["lessons"]]


# ---------------------------------------------------------------------------
# Course content
# ---------------------------------------------------------------------------


async def test_course_content_permissions_and_reorder(client: AsyncClient, actors: Actors) -> None:
    course = await _course_with_lessons(client, actors.admin)
    assert course["lessons_count"] == 3

    # Teachers edit lessons (lesson.manage) but do not create courses (no course.manage).
    denied = await client.post(
        f"{API}/courses", headers=bearer(actors.teacher), json={"title": "X1"}
    )
    assert denied.status_code == 403
    lesson_id = _lesson_ids(course)[0]
    edited = await client.patch(
        f"{API}/lessons/{lesson_id}", headers=bearer(actors.teacher), json={"content": "Yangi"}
    )
    assert edited.status_code == 200 and edited.json()["content"] == "Yangi"

    # Reorder swaps positions inside one transaction (deferred unique constraint).
    module = course["modules"][0]
    new_order = list(reversed([lesson["id"] for lesson in module["lessons"]]))
    reordered = await client.put(
        f"{API}/modules/{module['id']}/lessons/order",
        headers=bearer(actors.admin),
        json={"ids": new_order},
    )
    assert reordered.status_code == 200, reordered.text
    assert [lesson["id"] for lesson in reordered.json()["modules"][0]["lessons"]] == new_order

    incomplete = await client.put(
        f"{API}/modules/{module['id']}/lessons/order",
        headers=bearer(actors.admin),
        json={"ids": new_order[:1]},
    )
    assert incomplete.json()["error"]["code"] == "INVALID_ORDER"

    not_empty = await client.delete(f"{API}/modules/{module['id']}", headers=bearer(actors.admin))
    assert not_empty.json()["error"]["code"] == "MODULE_NOT_EMPTY"


# ---------------------------------------------------------------------------
# Groups and data scope
# ---------------------------------------------------------------------------


async def test_group_rules_and_teacher_scope(
    client: AsyncClient,
    actors: Actors,
    make_user: MakeUser,
    branch: uuid.UUID,
    other_branch: uuid.UUID,
) -> None:
    course = await _course_with_lessons(client, actors.admin)
    other_teacher = await make_user(
        "teacher2", role="Teacher", user_type=UserType.STAFF, branch_id=branch
    )
    foreign_teacher = await make_user(
        "teacher3", role="Teacher", user_type=UserType.STAFF, branch_id=other_branch
    )

    mine = await _group(client, actors.admin, course["id"], actors.teacher_user.id)
    theirs = await _group(client, actors.admin, course["id"], other_teacher.id, name="PY-13")

    duplicate = await client.post(
        f"{API}/groups",
        headers=bearer(actors.admin),
        json={
            "name": "py-12",
            "course_id": course["id"],
            "teacher_id": str(other_teacher.id),
            "start_date": "2026-11-02",
        },
    )
    assert duplicate.json()["error"]["code"] == "GROUP_NAME_TAKEN"
    wrong_branch = await client.post(
        f"{API}/groups",
        headers=bearer(actors.admin),
        json={
            "name": "PY-14",
            "course_id": course["id"],
            "teacher_id": str(foreign_teacher.id),
            "start_date": "2026-11-02",
        },
    )
    assert wrong_branch.json()["error"]["code"] == "TEACHER_INVALID"

    # A teacher sees and acts on their own groups only; others are reported as 404.
    listed = (await client.get(f"{API}/groups", headers=bearer(actors.teacher))).json()
    assert [g["id"] for g in listed["items"]] == [mine["id"]]
    assert (
        await client.get(f"{API}/groups/{theirs['id']}", headers=bearer(actors.teacher))
    ).status_code == 404
    lesson_id = _lesson_ids(course)[0]
    foreign_release = await client.post(
        f"{API}/groups/{theirs['id']}/releases",
        headers=bearer(actors.teacher),
        json={"lesson_id": lesson_id},
    )
    assert foreign_release.status_code == 404
    own_release = await client.post(
        f"{API}/groups/{mine['id']}/releases",
        headers=bearer(actors.teacher),
        json={"lesson_id": lesson_id},
    )
    assert own_release.status_code == 201, own_release.text
    again = await client.post(
        f"{API}/groups/{mine['id']}/releases",
        headers=bearer(actors.teacher),
        json={"lesson_id": lesson_id},
    )
    assert again.json()["error"]["code"] == "ALREADY_RELEASED"

    # Teachers cannot change groups or membership.
    assert (
        await client.patch(
            f"{API}/groups/{mine['id']}", headers=bearer(actors.teacher), json={"name": "X"}
        )
    ).status_code == 403

    # A released lesson cannot be deleted.
    blocked = await client.delete(f"{API}/lessons/{lesson_id}", headers=bearer(actors.admin))
    assert blocked.json()["error"]["code"] == "LESSON_RELEASED"

    # Deactivating a teacher with an open group is blocked (SPEC open question 3, default).
    deactivate = await client.post(
        f"{API}/staff/{actors.teacher_user.id}/deactivate", headers=bearer(actors.admin)
    )
    assert deactivate.json()["error"]["code"] == "TEACHER_HAS_OPEN_GROUPS"


async def test_teacher_sees_only_students_of_own_groups(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    course = await _course_with_lessons(client, actors.admin, lessons=1)
    group = await _group(client, actors.admin, course["id"], actors.teacher_user.id)
    inside = await make_user("ali", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    outside = await make_user("vali", role="Student", user_type=UserType.STUDENT, branch_id=branch)

    before = (await client.get(f"{API}/students", headers=bearer(actors.teacher))).json()
    assert before["total"] == 0
    added = await client.post(
        f"{API}/groups/{group['id']}/students",
        headers=bearer(actors.admin),
        json={"student_id": str(inside.id)},
    )
    assert added.status_code == 201, added.text

    after = (await client.get(f"{API}/students", headers=bearer(actors.teacher))).json()
    assert [s["id"] for s in after["items"]] == [str(inside.id)]
    assert (
        await client.get(f"{API}/students/{outside.id}", headers=bearer(actors.teacher))
    ).status_code == 404
    assert (
        await client.get(f"{API}/students/{inside.id}", headers=bearer(actors.teacher))
    ).status_code == 200


async def test_membership_rules(
    client: AsyncClient,
    actors: Actors,
    make_user: MakeUser,
    branch: uuid.UUID,
    other_branch: uuid.UUID,
) -> None:
    course = await _course_with_lessons(client, actors.admin, lessons=1)
    group = await _group(client, actors.admin, course["id"], actors.teacher_user.id)
    student = await make_user("ali", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    foreigner = await make_user(
        "olim", role="Student", user_type=UserType.STUDENT, branch_id=other_branch
    )
    url = f"{API}/groups/{group['id']}/students"

    other = await client.post(
        url, headers=bearer(actors.owner), json={"student_id": str(foreigner.id)}
    )
    assert other.json()["error"]["code"] == "STUDENT_OTHER_BRANCH"

    first = (
        await client.post(url, headers=bearer(actors.admin), json={"student_id": str(student.id)})
    ).json()
    dup = await client.post(url, headers=bearer(actors.admin), json={"student_id": str(student.id)})
    assert dup.json()["error"]["code"] == "ALREADY_MEMBER"

    # A student in a group cannot be moved to another branch.
    moved = await client.patch(
        f"{API}/students/{student.id}",
        headers=bearer(actors.owner),
        json={"branch_id": str(other_branch)},
    )
    assert moved.json()["error"]["code"] == "USER_HAS_OPEN_GROUPS"

    left = await client.patch(
        f"{url}/{first['id']}", headers=bearer(actors.admin), json={"status": "left"}
    )
    assert left.json()["left_at"] is not None
    ended = await client.patch(
        f"{url}/{first['id']}", headers=bearer(actors.admin), json={"status": "active"}
    )
    assert ended.json()["error"]["code"] == "MEMBERSHIP_ENDED"

    # Rejoining keeps history: a new row next to the old one.
    rejoin = await client.post(
        url, headers=bearer(actors.admin), json={"student_id": str(student.id)}
    )
    assert rejoin.status_code == 201 and rejoin.json()["id"] != first["id"]
    history = (await client.get(f"{url}?include_left=true", headers=bearer(actors.admin))).json()
    assert sorted(m["status"] for m in history) == ["active", "left"]


# ---------------------------------------------------------------------------
# Student cabinet and progress
# ---------------------------------------------------------------------------


async def test_student_sees_released_lessons_while_active(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    course = await _course_with_lessons(client, actors.admin, lessons=3)
    lessons = _lesson_ids(course)
    group = await _group(client, actors.admin, course["id"], actors.teacher_user.id)
    await make_user("ali", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    member = (
        await client.post(
            f"{API}/groups/{group['id']}/students",
            headers=bearer(actors.admin),
            json={"student_id": str(await _student_id(client, actors, "ali"))},
        )
    ).json()
    for lesson_id in lessons[:2]:
        await client.post(
            f"{API}/groups/{group['id']}/releases",
            headers=bearer(actors.teacher),
            json={"lesson_id": lesson_id},
        )
    student = await login(client, "ali")

    my = (await client.get(f"{API}/me/groups", headers=bearer(student))).json()
    assert my[0]["released"] == 2 and my[0]["completed"] == 0
    visible = (
        await client.get(f"{API}/me/groups/{group['id']}/lessons", headers=bearer(student))
    ).json()
    assert [lesson["id"] for lesson in visible] == lessons[:2]
    hidden = await client.get(f"{API}/me/lessons/{lessons[2]}", headers=bearer(student))
    assert hidden.status_code == 404

    done = await client.post(f"{API}/me/lessons/{lessons[0]}/complete", headers=bearer(student))
    assert done.json()["completed"] is True
    await client.post(
        f"{API}/me/lessons/{lessons[0]}/complete", headers=bearer(student)
    )  # idempotent

    progress = (
        await client.get(f"{API}/groups/{group['id']}/progress", headers=bearer(actors.teacher))
    ).json()
    assert progress["released"] == 2 and progress["lessons_total"] == 3
    assert progress["students"][0]["completed"] == 1 and progress["students"][0]["percent"] == 50

    # Frozen students lose access; returning to active restores it.
    await client.patch(
        f"{API}/groups/{group['id']}/students/{member['id']}",
        headers=bearer(actors.admin),
        json={"status": "frozen"},
    )
    assert (
        await client.get(f"{API}/me/lessons/{lessons[0]}", headers=bearer(student))
    ).status_code == 404
    await client.patch(
        f"{API}/groups/{group['id']}/students/{member['id']}",
        headers=bearer(actors.admin),
        json={"status": "active"},
    )
    assert (
        await client.get(f"{API}/me/lessons/{lessons[0]}", headers=bearer(student))
    ).status_code == 200

    # Staff cannot use the cabinet; students cannot use staff endpoints.
    assert (await client.get(f"{API}/me/groups", headers=bearer(actors.teacher))).status_code == 403
    assert (await client.get(f"{API}/groups", headers=bearer(student))).status_code == 403


async def _student_id(client: AsyncClient, actors: Actors, username: str) -> str:
    found = (
        await client.get(f"{API}/students?search={username}", headers=bearer(actors.admin))
    ).json()
    student_id: str = found["items"][0]["id"]
    return student_id


async def test_release_is_audited(client: AsyncClient, actors: Actors) -> None:
    course = await _course_with_lessons(client, actors.admin, lessons=1)
    group = await _group(client, actors.admin, course["id"], actors.teacher_user.id)
    await client.post(
        f"{API}/groups/{group['id']}/releases",
        headers=bearer(actors.teacher),
        json={"lesson_id": _lesson_ids(course)[0]},
    )
    log = (
        await client.get(f"{API}/audit-logs?action=lesson.release", headers=bearer(actors.owner))
    ).json()
    assert log["total"] == 1 and log["items"][0]["actor_id"] == str(actors.teacher_user.id)


# ---------------------------------------------------------------------------
# Planned pace
# ---------------------------------------------------------------------------


def test_sessions_held_counts_started_slots_in_tashkent() -> None:
    schedule = [
        {"weekday": 1, "start_time": "14:00", "duration_minutes": 90},  # Monday
        {"weekday": 3, "start_time": "14:00", "duration_minutes": 90},  # Wednesday
    ]
    start = date(2026, 11, 2)  # a Monday
    # Wednesday 2026-11-11, 13:59 local: Mon 2, Wed 4, Mon 9 held; Wed 11 not yet.
    before = datetime(2026, 11, 11, 13, 59, tzinfo=TASHKENT)
    assert sessions_held(schedule, start, None, now=before) == 3
    after = datetime(2026, 11, 11, 14, 0, tzinfo=TASHKENT)
    assert sessions_held(schedule, start, None, now=after) == 4
    # end_date caps the count; a future start counts nothing.
    assert sessions_held(schedule, start, date(2026, 11, 4), now=after) == 2
    assert sessions_held(schedule, date(2027, 1, 1), None, now=after) == 0
    assert sessions_held([], start, None, now=after) == 0
