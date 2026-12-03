"""Phase 7: monthly invoices, payments, discounts, cancellation, voiding and scope."""

import uuid
from datetime import timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import select

from app.core.db import get_sessionmaker
from app.modules.access.models import UserType
from app.modules.audit.models import AuditLog
from app.modules.payments.service import current_period, month_bounds
from tests.conftest import Actors, MakeUser, bearer, login

API = "/api/v1"
FEE = 500_000


async def _setup(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> dict[str, Any]:
    admin = bearer(actors.admin)
    course = (await client.post(f"{API}/courses", headers=admin, json={"title": "Py"})).json()
    start = current_period() - timedelta(days=40)
    group = await client.post(
        f"{API}/groups",
        headers=admin,
        json={
            "name": "P-1",
            "course_id": course["id"],
            "teacher_id": str(actors.teacher_user.id),
            "start_date": start.isoformat(),
            "monthly_fee": FEE,
        },
    )
    assert group.status_code == 201, group.text
    assert group.json()["monthly_fee"] == FEE
    gid = group.json()["id"]
    await client.patch(f"{API}/groups/{gid}", headers=admin, json={"status": "active"})
    ids, members = [], []
    for name in ("ali", "vali", "soli"):
        user = await make_user(name, role="Student", user_type=UserType.STUDENT, branch_id=branch)
        r = await client.post(
            f"{API}/groups/{gid}/students", headers=admin, json={"student_id": str(user.id)}
        )
        ids.append(str(user.id))
        members.append(r.json()["id"])
    # Frozen members are not charged.
    await client.patch(
        f"{API}/groups/{gid}/students/{members[2]}", headers=admin, json={"status": "frozen"}
    )
    return {"group": gid, "ali": ids[0], "vali": ids[1], "soli": ids[2]}


def _by_student(page: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {i["student"]["id"]: i for i in page["items"]}


async def test_invoices_and_payments(
    client: AsyncClient,
    actors: Actors,
    make_user: MakeUser,
    branch: uuid.UUID,
    other_branch: uuid.UUID,
) -> None:
    s = await _setup(client, actors, make_user, branch)
    admin, owner = bearer(actors.admin), bearer(actors.owner)
    period = current_period().isoformat()

    gen = await client.post(f"{API}/invoices/generate", headers=admin, json={"period": period})
    assert gen.json() == {"period": period, "created": 2, "skipped": 0}
    again = await client.post(f"{API}/invoices/generate", headers=admin, json={"period": period})
    assert again.json()["created"] == 0 and again.json()["skipped"] == 2
    # Students who joined after a month ended are not charged for it.
    previous = (current_period() - timedelta(days=1)).isoformat()
    past = await client.post(f"{API}/invoices/generate", headers=admin, json={"period": previous})
    assert past.json()["created"] == 0
    far = month_bounds(month_bounds(current_period())[1] + timedelta(days=1))[1] + timedelta(1)
    too_far = await client.post(
        f"{API}/invoices/generate", headers=admin, json={"period": far.isoformat()}
    )
    assert too_far.json()["error"]["code"] == "PERIOD_TOO_FAR"

    # A later fee change does not rewrite issued invoices.
    await client.patch(f"{API}/groups/{s['group']}", headers=admin, json={"monthly_fee": 1})
    listed = (await client.get(f"{API}/invoices", headers=admin, params={"period": period})).json()
    assert listed["total"] == 2
    rows = _by_student(listed)
    ali, vali = rows[s["ali"]], rows[s["vali"]]
    assert ali["amount"] == FEE and ali["status"] == "unpaid" and ali["remaining"] == FEE

    pay = f"{API}/invoices/{ali['id']}/payments"
    r = await client.post(pay, headers=admin, json={"amount": 200_000, "method": "cash"})
    assert r.status_code == 201 and r.json()["status"] == "partial"
    assert r.json()["remaining"] == 300_000
    over = await client.post(pay, headers=admin, json={"amount": 400_000, "method": "card"})
    assert over.json()["error"]["code"] == "AMOUNT_EXCEEDS_REMAINING"
    assert over.json()["error"]["details"]["remaining"] == 300_000
    r = await client.post(pay, headers=admin, json={"amount": 300_000, "method": "transfer"})
    detail = r.json()
    assert detail["status"] == "paid" and detail["paid"] == FEE and len(detail["payments"]) == 2

    summary = (
        await client.get(f"{API}/invoices/summary", headers=admin, params={"period": period})
    ).json()
    assert summary | {"period": None} == {
        "period": None,
        "invoices": 2,
        "due": 2 * FEE,
        "paid": FEE,
        "outstanding": FEE,
        "unpaid": 1,
        "partial": 0,
        "fully_paid": 1,
    }
    paid_only = await client.get(f"{API}/invoices", headers=admin, params={"status": "paid"})
    assert [i["id"] for i in paid_only.json()["items"]] == [ali["id"]]

    # Discounts: never above the amount, never below what is already paid.
    inv_url = f"{API}/invoices/{vali['id']}"
    too_big = await client.patch(inv_url, headers=admin, json={"discount": FEE + 1})
    assert too_big.json()["error"]["code"] == "DISCOUNT_TOO_LARGE"
    r = await client.patch(inv_url, headers=admin, json={"discount": 100_000, "note": "aka-uka"})
    assert r.json()["due"] == 400_000 and r.json()["note"] == "aka-uka"
    below = await client.patch(
        f"{API}/invoices/{ali['id']}", headers=admin, json={"discount": 100_000}
    )
    assert below.json()["error"]["code"] == "DISCOUNT_BELOW_PAID"

    # Paid invoices cannot be cancelled; voiding needs payment.void (not administrators).
    blocked = await client.post(
        f"{API}/invoices/{ali['id']}/cancel", headers=admin, json={"reason": "xato"}
    )
    assert blocked.json()["error"]["code"] == "INVOICE_HAS_PAYMENTS"
    last_payment = detail["payments"][0]["id"]
    void_url = f"{API}/payments/{last_payment}/void"
    assert (await client.post(void_url, headers=admin, json={"reason": "x"})).status_code == 403
    assert (await client.post(void_url, headers=owner, json={"reason": " "})).status_code == 422
    voided = await client.post(void_url, headers=owner, json={"reason": "Noto'g'ri summa"})
    assert voided.json()["status"] == "partial" and voided.json()["remaining"] == 300_000
    again_void = await client.post(void_url, headers=owner, json={"reason": "x"})
    assert again_void.json()["error"]["code"] == "PAYMENT_VOIDED"

    cancelled = await client.post(f"{inv_url}/cancel", headers=admin, json={"reason": "Ketdi"})
    assert cancelled.json()["status"] == "cancelled" and cancelled.json()["due"] == 0
    late_pay = await client.post(
        f"{inv_url}/payments", headers=admin, json={"amount": 1000, "method": "cash"}
    )
    assert late_pay.json()["error"]["code"] == "INVOICE_CANCELLED"
    # A cancelled month may be re-issued by hand; regeneration leaves it alone.
    regen = await client.post(f"{API}/invoices/generate", headers=admin, json={"period": period})
    assert regen.json()["created"] == 0
    manual = await client.post(
        f"{API}/invoices",
        headers=admin,
        json={"student_id": s["vali"], "group_id": s["group"], "period": period, "amount": 250_000},
    )
    assert manual.status_code == 201, manual.text
    assert manual.json()["amount"] == 250_000
    dup = await client.post(
        f"{API}/invoices",
        headers=admin,
        json={"student_id": s["vali"], "group_id": s["group"], "period": period},
    )
    assert dup.json()["error"]["code"] == "INVOICE_EXISTS"
    stranger = await make_user("x1", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    outsider = await client.post(
        f"{API}/invoices",
        headers=admin,
        json={"student_id": str(stranger.id), "group_id": s["group"], "period": period},
    )
    assert outsider.json()["error"]["code"] == "STUDENT_NOT_IN_GROUP"

    # Student view: own live invoices and payments only, no staff names.
    ali_token = await login(client, "ali")
    mine = (await client.get(f"{API}/me/billing", headers=bearer(ali_token))).json()
    assert mine["outstanding"] == 300_000
    [inv] = mine["invoices"]
    assert [p["amount"] for p in inv["payments"]] == [200_000]
    assert inv["payments"][0]["received_by"] is None
    assert (await client.get(f"{API}/me/billing", headers=admin)).status_code == 403

    # Scope: teachers have no access; another branch sees nothing; owner may narrow by branch.
    assert (await client.get(f"{API}/invoices", headers=bearer(actors.teacher))).status_code == 403
    await make_user(
        "admin2", role="Administrator", user_type=UserType.STAFF, branch_id=other_branch
    )
    other = bearer(await login(client, "admin2"))
    assert (await client.get(f"{API}/invoices", headers=other)).json()["total"] == 0
    assert (await client.get(f"{API}/invoices/{ali['id']}", headers=other)).status_code == 404
    narrowed = await client.get(
        f"{API}/invoices", headers=owner, params={"branch_id": str(other_branch)}
    )
    assert narrowed.json()["total"] == 0

    async with get_sessionmaker()() as session:
        actions = set(
            (
                await session.scalars(
                    select(AuditLog.action).where(
                        AuditLog.action.like("invoice.%") | AuditLog.action.like("payment.%")
                    )
                )
            ).all()
        )
    assert actions == {
        "invoice.generate",
        "invoice.create",
        "invoice.update",
        "invoice.cancel",
        "payment.create",
        "payment.void",
    }
