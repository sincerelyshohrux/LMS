"""Phase 14: automatic coins, payment reminders, the debtors overview and monthly trends."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import update

from app.core.db import get_sessionmaker
from app.modules.attendance.service import today_tashkent
from app.modules.payments.models import Invoice
from app.modules.payments.reminders import run_daily
from app.modules.payments.service import current_period
from tests.conftest import Actors, MakeUser, bearer, login
from tests.test_assignments import _assignment, _submit
from tests.test_assignments import _setup as assignments_setup
from tests.test_payments import FEE
from tests.test_payments import _setup as payments_setup
from tests.test_quizzes import _correct, _quiz
from tests.test_rewards import _enable

API = "/api/v1"


async def _balance(client: AsyncClient, token: str) -> int:
    r = await client.get(f"{API}/me/coins", headers=bearer(token))
    assert r.status_code == 200, r.text
    return int(r.json()["balance"])


async def _mark(
    client: AsyncClient, actors: Actors, group: str, student: uuid.UUID, st: str
) -> None:
    r = await client.put(
        f"{API}/groups/{group}/attendance/{today_tashkent()}",
        headers=bearer(actors.teacher),
        json={"marks": [{"student_id": str(student), "status": st}]},
    )
    assert r.status_code == 200, r.text


async def test_automatic_coins(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s = await assignments_setup(client, actors, make_user, branch)
    rules_url = f"{API}/rewards/auto-rules"
    rules = {"attendance": 2, "homework": 5, "homework_percent": 80, "quiz": 3, "quiz_percent": 80}
    assert (await client.get(rules_url, headers=bearer(actors.admin))).json()["attendance"] == 0
    teacher_put = await client.put(rules_url, headers=bearer(actors.teacher), json=rules)
    assert teacher_put.status_code == 403
    assert (await client.put(rules_url, headers=bearer(actors.admin), json=rules)).json() == rules

    # Coins switched off: the rules wait.
    await _mark(client, actors, s.group_id, s.student_id, "present")
    await _enable(client, actors)
    assert await _balance(client, s.student) == 0
    await _mark(client, actors, s.group_id, s.student_id, "absent")
    await _mark(client, actors, s.group_id, s.student_id, "present")
    assert await _balance(client, s.student) == 2
    # Late is not on time: the coins go back; coming back to present earns them again.
    await _mark(client, actors, s.group_id, s.student_id, "late")
    assert await _balance(client, s.student) == 0
    await _mark(client, actors, s.group_id, s.student_id, "present")
    assert await _balance(client, s.student) == 2

    a = await _assignment(client, actors.teacher, s.group_id, max_score=10)
    sub = (await _submit(client, s.student, a["id"], text="Javob")).json()["submissions"][0]
    grade = f"{API}/submissions/{sub['id']}/grade"
    await client.post(grade, headers=bearer(actors.teacher), json={"score": 7})
    assert await _balance(client, s.student) == 2  # 70% < 80%
    await client.post(grade, headers=bearer(actors.teacher), json={"score": 8})
    assert await _balance(client, s.student) == 7
    await client.post(grade, headers=bearer(actors.teacher), json={"score": 9})
    assert await _balance(client, s.student) == 7  # once per assignment

    quiz = await _quiz(client, actors.teacher, s.group_id)
    attempt = (
        await client.post(f"{API}/me/quizzes/{quiz['id']}/attempts", headers=bearer(s.student))
    ).json()
    done = await client.post(
        f"{API}/me/quiz-attempts/{attempt['id']}/submit",
        headers=bearer(s.student),
        json={"answers": _correct(quiz)},  # 5 of 6 points = 83%
    )
    assert done.json()["score"] == 5
    assert await _balance(client, s.student) == 10

    mine = (await client.get(f"{API}/me/coins", headers=bearer(s.student))).json()
    live = [t for t in mine["transactions"] if t["kind"] == "award" and not t["revoked"]]
    assert sorted((t["reason"], t["amount"], t["auto"]) for t in live) == [
        ("attendance", 2, True),
        ("homework", 5, True),
        ("quiz", 3, True),
    ]
    assert all(t["created_by"] is None for t in live)
    kinds = [
        n["kind"]
        for n in (await client.get(f"{API}/me/notifications", headers=bearer(s.student))).json()[
            "items"
        ]
    ]
    assert kinds.count("coin.awarded") == 4  # attendance twice, homework, quiz


async def _invoices(client: AsyncClient, actors: Actors) -> dict[str, dict[str, Any]]:
    admin = bearer(actors.admin)
    await client.post(
        f"{API}/invoices/generate", headers=admin, json={"period": current_period().isoformat()}
    )
    items = (await client.get(f"{API}/invoices", headers=admin)).json()["items"]
    return {i["student"]["id"]: i for i in items}


async def _run_reminders() -> int:
    async with get_sessionmaker()() as session:
        return await run_daily(session)


async def test_payment_reminders_and_debtors(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s = await payments_setup(client, actors, make_user, branch)
    admin = bearer(actors.admin)
    by_student = await _invoices(client, actors)
    await client.post(
        f"{API}/invoices/{by_student[s['ali']]['id']}/payments",
        headers=admin,
        json={"amount": 200_000, "method": "cash"},
    )

    url = f"{API}/invoices/reminders"
    assert (await client.get(url, headers=admin)).json() == {
        "enabled": False,
        "day": 5,
        "repeat_days": 7,
    }
    assert await _run_reminders() == 0  # switched off
    settings = {"enabled": True, "day": 1, "repeat_days": 7}
    assert (await client.put(url, headers=bearer(actors.teacher), json=settings)).status_code == 403
    assert (await client.put(url, headers=admin, json=settings)).json() == settings

    assert await _run_reminders() == 2  # ali and vali; soli is frozen and not billed
    assert await _run_reminders() == 0  # not again within repeat_days
    remind = await client.post(f"{API}/invoices/remind", headers=admin)
    assert remind.json() == {"students": 0}  # everyone was reminded today
    async with get_sessionmaker()() as session:
        await session.execute(
            update(Invoice).values(reminded_at=datetime.now(UTC) - timedelta(days=8))
        )
        await session.commit()
    assert await _run_reminders() == 2

    ali = bearer(await login(client, "ali"))
    items = (await client.get(f"{API}/me/notifications", headers=ali)).json()["items"]
    assert [n["kind"] for n in items] == ["invoice.due", "invoice.due"]
    assert items[0]["data"] == {"total": FEE - 200_000, "months": 1}
    assert items[0]["link"] == "/cabinet"

    debtors = (await client.get(f"{API}/invoices/debtors", headers=admin)).json()
    assert debtors["total_debt"] == 2 * FEE - 200_000 and debtors["debtors"] == 2
    assert [(d["student"]["id"], d["debt"]) for d in debtors["top"]] == [
        (s["vali"], FEE),
        (s["ali"], FEE - 200_000),
    ]
    assert (
        await client.get(f"{API}/invoices/debtors", headers=bearer(actors.teacher))
    ).status_code == 403


async def test_dashboard_trends(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s = await payments_setup(client, actors, make_user, branch)
    by_student = await _invoices(client, actors)
    await client.post(
        f"{API}/invoices/{by_student[s['vali']]['id']}/payments",
        headers=bearer(actors.admin),
        json={"amount": 150_000, "method": "card"},
    )
    await _mark(client, actors, s["group"], uuid.UUID(s["ali"]), "present")
    await _mark(client, actors, s["group"], uuid.UUID(s["vali"]), "absent")

    r = await client.get(
        f"{API}/dashboard/trends", headers=bearer(actors.admin), params={"months": 3}
    )
    assert r.status_code == 200, r.text
    months = r.json()["months"]
    assert [m["month"] for m in months][-1] == current_period().isoformat()
    assert len(months) == 3 and months[0]["month"] < months[1]["month"]
    now = months[-1]
    assert (now["revenue"], now["invoiced"], now["attendance"], now["coins_earned"]) == (
        150_000,
        2 * FEE,
        50.0,
        0,
    )
    assert months[0]["revenue"] == 0 and months[0]["attendance"] is None
    teacher = await client.get(f"{API}/dashboard/trends", headers=bearer(actors.teacher))
    assert teacher.status_code == 403
