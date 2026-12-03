"""Phase 13: coin leaderboard, notifications, timetable clashes and Excel reports."""

import io
import uuid
import zipfile
from typing import Any

from httpx import AsyncClient

from app.modules.access.models import UserType
from app.modules.payments.service import current_period
from tests.conftest import Actors, MakeUser, bearer
from tests.test_payments import _setup as payments_setup
from tests.test_rewards import _award, _enable, _reward
from tests.test_rewards import _setup as rewards_setup

API = "/api/v1"


async def test_leaderboard(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s = await rewards_setup(client, actors, make_user, branch)
    board = f"{API}/rewards/leaderboard"
    assert (await client.get(board, headers=bearer(actors.admin))).status_code == 403
    await _enable(client, actors)
    await _award(client, actors.teacher, s["group"], s["ali"], 10)
    await _award(client, actors.teacher, s["group"], s["vali"], 4)
    second = await _award(client, actors.teacher, s["group"], s["vali"], 6)
    # Spending does not lower a place; a revoked award does.
    reward = await _reward(client, actors, 5)
    r = await client.post(f"{API}/me/rewards/{reward['id']}/redeem", headers=s["ali_token"])
    assert r.status_code == 201

    rows = (await client.get(board, headers=bearer(actors.admin))).json()["rows"]
    assert [(x["rank"], x["earned"]) for x in rows] == [(1, 10), (1, 10)]
    ali = next(x for x in rows if x["student"]["id"] == s["ali"])
    assert ali["balance"] == 5

    await client.post(f"{API}/coins/{second.json()['id']}/revoke", headers=bearer(actors.teacher))
    rows = (
        await client.get(
            board,
            headers=bearer(actors.teacher),
            params={"group_id": s["group"], "period": "month"},
        )
    ).json()["rows"]
    assert [(x["student"]["id"], x["rank"], x["earned"]) for x in rows] == [
        (s["ali"], 1, 10),
        (s["vali"], 2, 4),
    ]
    # Students have no staff permissions.
    assert (await client.get(board, headers=s["ali_token"])).status_code == 403

    mine = (await client.get(f"{API}/me/leaderboard", headers=s["vali_token"])).json()
    assert len(mine) == 1 and mine[0]["my_rank"] == 2 and mine[0]["my_earned"] == 4
    assert all(row["balance"] is None for row in mine[0]["rows"])


async def test_notifications(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s = await rewards_setup(client, actors, make_user, branch)
    await _enable(client, actors)
    await _award(client, actors.teacher, s["group"], s["ali"], 20)
    url = f"{API}/me/notifications"
    page = (await client.get(url, headers=s["ali_token"])).json()
    assert page["unread"] == 1 and page["total"] == 1
    first = page["items"][0]
    assert first["kind"] == "coin.awarded" and first["data"]["amount"] == 20
    assert first["link"] == "/cabinet/rewards"

    # Someone else cannot read it.
    other = await client.post(f"{url}/{first['id']}/read", headers=s["vali_token"])
    assert other.status_code == 404

    reward = await _reward(client, actors, 5)
    redemption = (
        await client.post(f"{API}/me/rewards/{reward['id']}/redeem", headers=s["ali_token"])
    ).json()
    # Staff who manage rewards hear about the request (admin and owner); the teacher does not.
    admin_items = (await client.get(url, headers=bearer(actors.admin))).json()["items"]
    assert [n["kind"] for n in admin_items] == ["redemption.new"]
    assert admin_items[0]["data"]["reward"] == reward["title"]
    assert (await client.get(f"{url}/unread-count", headers=bearer(actors.teacher))).json() == {
        "unread": 0
    }

    await client.post(
        f"{API}/redemptions/{redemption['id']}/issue", headers=bearer(actors.admin), json={}
    )
    kinds = [n["kind"] for n in (await client.get(url, headers=s["ali_token"])).json()["items"]]
    assert kinds == ["reward.issued", "coin.awarded"]

    read = await client.post(f"{url}/{first['id']}/read", headers=s["ali_token"])
    assert read.json()["read_at"] is not None
    assert (await client.get(f"{url}/unread-count", headers=s["ali_token"])).json()["unread"] == 1
    await client.post(f"{url}/read-all", headers=s["ali_token"])
    assert (await client.get(f"{url}/unread-count", headers=s["ali_token"])).json()["unread"] == 0


async def _group(
    client: AsyncClient,
    actors: Actors,
    course: str,
    name: str,
    teacher: uuid.UUID,
    slots: list[dict[str, Any]],
    room: str | None,
) -> str:
    r = await client.post(
        f"{API}/groups",
        headers=bearer(actors.admin),
        json={
            "name": name,
            "course_id": course,
            "teacher_id": str(teacher),
            "start_date": "2026-09-01",
            "schedule": slots,
            "room": room,
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["room"] == (room.strip() if room else None)
    return str(r.json()["id"])


async def test_timetable_clashes(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    admin = bearer(actors.admin)
    other_teacher = await make_user(
        "teacher2", role="Teacher", user_type=UserType.STAFF, branch_id=branch
    )
    course = (await client.post(f"{API}/courses", headers=admin, json={"title": "Py"})).json()["id"]
    mon = {"weekday": 1, "start_time": "10:00", "duration_minutes": 90}
    a = await _group(client, actors, course, "A", actors.teacher_user.id, [mon], "101")
    # Same teacher, overlapping 11:00-11:30.
    b = await _group(
        client,
        actors,
        course,
        "B",
        actors.teacher_user.id,
        [{"weekday": 1, "start_time": "11:00", "duration_minutes": 60}],
        None,
    )
    # Other teacher, same room (spelled differently), right after A ends: no clash.
    await _group(
        client,
        actors,
        course,
        "C",
        other_teacher.id,
        [{"weekday": 1, "start_time": "11:30", "duration_minutes": 60}],
        " 101 ",
    )
    # Other teacher, same room, Monday 10:30: room clash with A.
    d = await _group(
        client,
        actors,
        course,
        "D",
        other_teacher.id,
        [{"weekday": 1, "start_time": "10:30", "duration_minutes": 30}],
        "101",
    )
    table = (await client.get(f"{API}/schedule", headers=admin)).json()
    assert len(table["groups"]) == 4
    found = {
        (
            c["kind"],
            frozenset((c["first"]["id"], c["second"]["id"])),
            c["start_time"],
            c["end_time"],
        )
        for c in table["clashes"]
    }
    assert found == {
        ("teacher", frozenset((a, b)), "11:00:00", "11:30:00"),
        ("room", frozenset((a, d)), "10:30:00", "11:00:00"),
    }

    # The teacher sees only their own groups.
    mine = (await client.get(f"{API}/schedule", headers=bearer(actors.teacher))).json()
    assert {g["id"] for g in mine["groups"]} == {a, b}

    check = await client.post(
        f"{API}/schedule/check",
        headers=admin,
        json={
            "teacher_id": str(other_teacher.id),
            "room": "202",
            "schedule": [{"weekday": 1, "start_time": "10:45", "duration_minutes": 30}],
            "start_date": "2026-10-01",
        },
    )
    assert [(c["kind"], c["second"]["name"]) for c in check.json()] == [("teacher", "D")]
    # Editing D itself does not clash with D.
    check = await client.post(
        f"{API}/schedule/check",
        headers=admin,
        json={
            "group_id": d,
            "teacher_id": str(other_teacher.id),
            "room": None,
            "schedule": [{"weekday": 1, "start_time": "10:30", "duration_minutes": 30}],
            "start_date": "2026-09-01",
        },
    )
    assert check.json() == []
    assert (
        await client.post(
            f"{API}/schedule/check", headers=bearer(actors.teacher), json={"teacher_id": str(d)}
        )
    ).status_code == 403


def _sheet(content: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        assert "xl/workbook.xml" in z.namelist()
        return z.read("xl/worksheets/sheet1.xml").decode()


async def test_reports(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s = await payments_setup(client, actors, make_user, branch)
    admin = bearer(actors.admin)
    period = current_period().isoformat()
    await client.post(f"{API}/invoices/generate", headers=admin, json={"period": period})
    invoices = (await client.get(f"{API}/invoices", headers=admin)).json()["items"]
    ali = next(i for i in invoices if i["student"]["id"] == s["ali"])
    await client.post(
        f"{API}/invoices/{ali['id']}/payments",
        headers=admin,
        json={"amount": 200_000, "method": "cash"},
    )

    r = await client.get(
        f"{API}/reports/payments.xlsx", headers=admin, params={"month": period[:7], "lang": "ru"}
    )
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert "attachment" in r.headers["content-disposition"]
    sheet = _sheet(r.content)
    assert "Ученик" in sheet and "<v>200000</v>" in sheet and "Наличные" in sheet

    debtors = _sheet((await client.get(f"{API}/reports/debtors.xlsx", headers=admin)).content)
    assert "Qarz" in debtors and "<v>300000</v>" in debtors

    att = await client.get(
        f"{API}/reports/attendance.xlsx", headers=admin, params={"group_id": s["group"]}
    )
    assert att.status_code == 200 and "Davomat %" in _sheet(att.content)
    grades = await client.get(
        f"{API}/reports/grades.xlsx",
        headers=bearer(actors.teacher),
        params={"group_id": s["group"]},
    )
    assert grades.status_code == 200 and "Jami ball" in _sheet(grades.content)

    # Teachers cannot export money; out-of-scope groups are 404.
    assert (
        await client.get(f"{API}/reports/payments.xlsx", headers=bearer(actors.teacher))
    ).status_code == 403
    bad = await client.get(
        f"{API}/reports/grades.xlsx", headers=admin, params={"group_id": str(uuid.uuid4())}
    )
    assert bad.status_code == 404
    bad_month = await client.get(
        f"{API}/reports/payments.xlsx", headers=admin, params={"month": "2026-13"}
    )
    assert bad_month.status_code == 422
