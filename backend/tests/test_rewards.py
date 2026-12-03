"""Phase 12: coins awarded by teachers, the rewards shop and prize requests."""

import uuid
from typing import Any

import httpx
from httpx import AsyncClient
from sqlalchemy import select

from app.core.db import get_sessionmaker
from app.modules.access.models import UserType
from app.modules.audit.models import AuditLog
from tests.conftest import Actors, MakeUser, bearer, login
from tests.test_media import PNG, _complete, _upload

API = "/api/v1"


async def _setup(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> dict[str, Any]:
    admin = bearer(actors.admin)
    course = (await client.post(f"{API}/courses", headers=admin, json={"title": "Py"})).json()
    group = await client.post(
        f"{API}/groups",
        headers=admin,
        json={
            "name": "C-1",
            "course_id": course["id"],
            "teacher_id": str(actors.teacher_user.id),
            "start_date": "2026-09-01",
        },
    )
    assert group.status_code == 201, group.text
    gid = group.json()["id"]
    await client.patch(f"{API}/groups/{gid}", headers=admin, json={"status": "active"})
    ids = {}
    for name in ("ali", "vali"):
        user = await make_user(name, role="Student", user_type=UserType.STUDENT, branch_id=branch)
        r = await client.post(
            f"{API}/groups/{gid}/students", headers=admin, json={"student_id": str(user.id)}
        )
        assert r.status_code == 201, r.text
        ids[name] = str(user.id)
    outsider = await make_user("soli", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    return {
        "group": gid,
        "ali": ids["ali"],
        "vali": ids["vali"],
        "soli": str(outsider.id),
        "ali_token": bearer(await login(client, "ali")),
        "vali_token": bearer(await login(client, "vali")),
    }


async def _enable(client: AsyncClient, actors: Actors) -> None:
    r = await client.put(
        f"{API}/rewards/settings", headers=bearer(actors.admin), json={"enabled": True}
    )
    assert r.status_code == 200 and r.json() == {"enabled": True}


async def _award(
    client: AsyncClient, token: str, group: str, student: str, amount: int
) -> httpx.Response:
    return await client.post(
        f"{API}/groups/{group}/coins",
        headers=bearer(token),
        json={"student_id": student, "amount": amount, "reason": "homework", "note": " Zo'r "},
    )


async def _reward(
    client: AsyncClient, actors: Actors, price: int, stock: int | None = None, **extra: Any
) -> dict[str, Any]:
    r = await client.post(
        f"{API}/rewards",
        headers=bearer(actors.admin),
        json={"title": f"Sovg'a {price}", "price": price, "stock": stock, **extra},
    )
    assert r.status_code == 201, r.text
    return dict(r.json())


async def _balance(client: AsyncClient, headers: dict[str, str]) -> int:
    r = await client.get(f"{API}/me/coins", headers=headers)
    assert r.status_code == 200, r.text
    return int(r.json()["balance"])


async def test_switched_off_until_enabled(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s = await _setup(client, actors, make_user, branch)
    assert (await client.get(f"{API}/rewards/settings", headers=s["ali_token"])).json() == {
        "enabled": False
    }
    blocked = await _award(client, actors.teacher, s["group"], s["ali"], 5)
    assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "COINS_DISABLED"
    assert (await client.get(f"{API}/me/coins", headers=s["ali_token"])).status_code == 403
    assert (await client.get(f"{API}/rewards", headers=s["ali_token"])).status_code == 403
    # Whoever manages rewards can prepare the shop before switching it on.
    await _reward(client, actors, 10)
    assert len((await client.get(f"{API}/rewards", headers=bearer(actors.admin))).json()) == 1
    # Teachers cannot switch it on.
    r = await client.put(
        f"{API}/rewards/settings", headers=bearer(actors.teacher), json={"enabled": True}
    )
    assert r.status_code == 403
    await _enable(client, actors)
    assert (await _award(client, actors.teacher, s["group"], s["ali"], 5)).status_code == 201
    async with get_sessionmaker()() as session:
        assert await session.scalar(select(AuditLog.id).where(AuditLog.action == "rewards.enable"))


async def test_award_shop_redeem_reject_issue(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s = await _setup(client, actors, make_user, branch)
    await _enable(client, actors)

    awarded = await _award(client, actors.teacher, s["group"], s["ali"], 30)
    assert awarded.status_code == 201, awarded.text
    assert awarded.json()["note"] == "Zo'r" and awarded.json()["created_by"]["full_name"]
    assert (await _award(client, actors.teacher, s["group"], s["vali"], 5)).status_code == 201
    outsider = await _award(client, actors.teacher, s["group"], s["soli"], 5)
    assert outsider.json()["error"]["code"] == "STUDENT_NOT_IN_GROUP"
    assert (await _award(client, actors.teacher, s["group"], s["ali"], 0)).status_code == 422
    assert (await _award(client, actors.teacher, s["group"], s["ali"], 101)).status_code == 422

    coins = (
        await client.get(f"{API}/groups/{s['group']}/coins", headers=bearer(actors.teacher))
    ).json()
    by_name = {m["student"]["full_name"]: m for m in coins["members"]}
    assert len(by_name) == 2 and {m["balance"] for m in coins["members"]} == {30, 5}
    assert len(coins["recent"]) == 2

    # Prize pictures: reward.manage uploads them, a teacher may not.
    teacher_upload = await client.post(
        f"{API}/media/uploads",
        headers=bearer(actors.teacher),
        json={"filename": "a.png", "mime_type": "image/png", "size": 10, "purpose": "reward_image"},
    )
    assert teacher_upload.status_code == 403
    image = await _upload(
        client, actors.admin, PNG, name="kitob.png", mime="image/png", purpose="reward_image"
    )
    assert (await _complete(client, actors.admin, image)).status_code == 200
    book = await _reward(client, actors, 20, stock=1, image_id=image["media"]["id"])
    big = await _reward(client, actors, 50)
    hidden = await _reward(client, actors, 1, is_active=False)

    shop = (await client.get(f"{API}/rewards", headers=s["ali_token"])).json()
    assert [r["id"] for r in shop] == [book["id"], big["id"]]  # hidden prizes stay hidden
    assert shop[0]["image_url"] and "X-Amz-Signature" in shop[0]["image_url"]
    async with httpx.AsyncClient() as s3:
        assert (await s3.get(shop[0]["image_url"])).content == PNG
    assert (
        await client.post(f"{API}/me/rewards/{hidden['id']}/redeem", headers=s["ali_token"])
    ).status_code == 404

    poor = await client.post(f"{API}/me/rewards/{big['id']}/redeem", headers=s["vali_token"])
    assert poor.json()["error"]["code"] == "NOT_ENOUGH_COINS"
    assert poor.json()["error"]["details"] == {"balance": 5, "price": 50}

    req = await client.post(f"{API}/me/rewards/{book['id']}/redeem", headers=s["ali_token"])
    assert req.status_code == 201, req.text
    assert req.json()["status"] == "pending" and req.json()["price"] == 20
    assert await _balance(client, s["ali_token"]) == 10
    sold_out = await client.post(f"{API}/me/rewards/{book['id']}/redeem", headers=s["ali_token"])
    assert sold_out.json()["error"]["code"] == "OUT_OF_STOCK"

    queue = await client.get(f"{API}/redemptions?status=pending", headers=bearer(actors.admin))
    items = queue.json()["items"]
    assert queue.json()["total"] == 1 and items[0]["student_balance"] == 10
    # Teachers do not run the shop.
    assert (
        await client.get(f"{API}/redemptions", headers=bearer(actors.teacher))
    ).status_code == 403

    rid = req.json()["id"]
    rejected = await client.post(
        f"{API}/redemptions/{rid}/reject", headers=bearer(actors.admin), json={"note": "Tugagan"}
    )
    assert rejected.status_code == 200 and rejected.json()["status"] == "rejected"
    assert await _balance(client, s["ali_token"]) == 30
    again = await client.post(
        f"{API}/redemptions/{rid}/issue", headers=bearer(actors.admin), json={}
    )
    assert again.json()["error"]["code"] == "REDEMPTION_DECIDED"

    # Stock came back; this time the prize is handed over.
    second = await client.post(f"{API}/me/rewards/{book['id']}/redeem", headers=s["ali_token"])
    issued = await client.post(
        f"{API}/redemptions/{second.json()['id']}/issue", headers=bearer(actors.admin), json={}
    )
    assert issued.json()["status"] == "issued" and issued.json()["decided_by"]["full_name"]

    mine = (await client.get(f"{API}/me/coins", headers=s["ali_token"])).json()
    assert mine["balance"] == 10
    assert [t["kind"] for t in mine["transactions"]] == ["redeem", "refund", "redeem", "award"]
    assert mine["transactions"][0]["reward_title"] == "Sovg'a 20"
    assert [r["status"] for r in mine["redemptions"]] == ["issued", "rejected"]
    assert all(r["decided_by"] is None for r in mine["redemptions"])

    async with get_sessionmaker()() as session:
        actions = set(await session.scalars(select(AuditLog.action)))
    assert {"coin.award", "reward.create", "reward.redeem", "reward.rejected"} <= actions
    assert "reward.issued" in actions


async def test_revoke_and_cancel(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s = await _setup(client, actors, make_user, branch)
    await _enable(client, actors)
    tx = (await _award(client, actors.teacher, s["group"], s["ali"], 10)).json()
    back = await client.post(f"{API}/coins/{tx['id']}/revoke", headers=bearer(actors.teacher))
    assert back.status_code == 200 and back.json()["amount"] == -10
    assert await _balance(client, s["ali_token"]) == 0
    twice = await client.post(f"{API}/coins/{tx['id']}/revoke", headers=bearer(actors.teacher))
    assert twice.json()["error"]["code"] == "ALREADY_REVOKED"
    recent = (
        await client.get(f"{API}/groups/{s['group']}/coins", headers=bearer(actors.teacher))
    ).json()["recent"]
    assert any(t["id"] == tx["id"] and t["revoked"] for t in recent)

    # Coins already spent cannot be taken back; a cancelled request refunds them.
    tx = (await _award(client, actors.teacher, s["group"], s["ali"], 20)).json()
    prize = await _reward(client, actors, 15, stock=3)
    req = await client.post(f"{API}/me/rewards/{prize['id']}/redeem", headers=s["ali_token"])
    spent = await client.post(f"{API}/coins/{tx['id']}/revoke", headers=bearer(actors.teacher))
    assert spent.json()["error"]["code"] == "COINS_ALREADY_SPENT"
    other = await client.post(
        f"{API}/me/redemptions/{req.json()['id']}/cancel", headers=s["vali_token"]
    )
    assert other.status_code == 404
    cancelled = await client.post(
        f"{API}/me/redemptions/{req.json()['id']}/cancel", headers=s["ali_token"]
    )
    assert cancelled.json()["status"] == "cancelled"
    assert await _balance(client, s["ali_token"]) == 20
    rewards = (await client.get(f"{API}/rewards", headers=s["ali_token"])).json()
    assert rewards[0]["stock"] == 3

    # Another teacher sees neither the group nor its awards.
    await make_user("teacher2", role="Teacher", user_type=UserType.STAFF, branch_id=branch)
    t2 = await login(client, "teacher2")
    assert (await _award(client, t2, s["group"], s["ali"], 5)).status_code == 404
    assert (
        await client.post(f"{API}/coins/{tx['id']}/revoke", headers=bearer(t2))
    ).status_code == 404


async def test_branch_scope_of_requests(
    client: AsyncClient,
    actors: Actors,
    make_user: MakeUser,
    branch: uuid.UUID,
    other_branch: uuid.UUID,
) -> None:
    s = await _setup(client, actors, make_user, branch)
    await _enable(client, actors)
    await _award(client, actors.teacher, s["group"], s["ali"], 10)
    prize = await _reward(client, actors, 5)
    req = await client.post(f"{API}/me/rewards/{prize['id']}/redeem", headers=s["ali_token"])
    await make_user(
        "admin2", role="Administrator", user_type=UserType.STAFF, branch_id=other_branch
    )
    other_admin = bearer(await login(client, "admin2"))
    assert (await client.get(f"{API}/redemptions", headers=other_admin)).json()["total"] == 0
    r = await client.post(
        f"{API}/redemptions/{req.json()['id']}/issue", headers=other_admin, json={}
    )
    assert r.status_code == 404
