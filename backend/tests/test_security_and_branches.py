"""Branch management scope, activity monitoring visibility and HTTP-level protections."""

import uuid

from httpx import AsyncClient

from app.modules.access.models import UserType
from tests.conftest import PASSWORD, Actors, MakeUser, bearer, login


async def test_head_admin_creates_branches_branch_admin_cannot(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    await make_user("head", role="Head Administrator", user_type=UserType.STAFF, branch_id=branch)
    head = await login(client, "head")

    created = await client.post(
        "/api/v1/branches", headers=bearer(head), json={"name": "Sergeli", "address": "Toshkent"}
    )
    assert created.status_code == 201, created.text
    names = {b["name"] for b in (await client.get("/api/v1/branches", headers=bearer(head))).json()}
    assert "Sergeli" in names

    # A branch admin has no branch.manage; even if granted, branch scope is not enough.
    denied = await client.post(
        "/api/v1/branches", headers=bearer(actors.admin), json={"name": "Chorsu"}
    )
    assert denied.status_code == 403
    await client.put(
        f"/api/v1/staff/{actors.admin_user.id}/permissions",
        headers=bearer(actors.owner),
        json={"overrides": [{"code": "branch.manage", "effect": "grant"}]},
    )
    still_denied = await client.post(
        "/api/v1/branches", headers=bearer(actors.admin), json={"name": "Chorsu"}
    )
    assert still_denied.json()["error"]["code"] == "CENTER_SCOPE_REQUIRED"


async def test_branch_admin_cannot_assign_center_wide_role(
    client: AsyncClient, actors: Actors
) -> None:
    roles = (await client.get("/api/v1/roles", headers=bearer(actors.admin))).json()
    head_role = next(r for r in roles if r["name"] == "Head Administrator")
    r = await client.post(
        "/api/v1/staff",
        headers=bearer(actors.admin),
        json={"full_name": "Wannabe Head", "username": "wannabe", "role_id": head_role["id"]},
    )
    assert r.status_code == 403


async def test_deactivated_branch_blocks_login_and_ends_sessions(
    client: AsyncClient, actors: Actors, branch: uuid.UUID
) -> None:
    r = await client.patch(
        f"/api/v1/branches/{branch}", headers=bearer(actors.owner), json={"is_active": False}
    )
    assert r.status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=bearer(actors.teacher))).status_code == 401
    blocked = await client.post(
        "/api/v1/auth/login", json={"identifier": "teacher", "password": PASSWORD}
    )
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "BRANCH_INACTIVE"


async def test_admin_sees_branch_activity_but_not_owner_activity(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    # Owner acts in the admin's branch; the teacher acts too.
    await client.post(
        "/api/v1/students",
        headers=bearer(actors.owner),
        json={"full_name": "By Owner", "username": "byowner", "branch_id": str(branch)},
    )
    await client.post(
        "/api/v1/auth/change-password",
        headers=bearer(actors.teacher),
        json={"current_password": PASSWORD, "new_password": "Teacher-new-77"},
    )

    logs = (await client.get("/api/v1/audit-logs", headers=bearer(actors.admin))).json()
    actors_seen = {i["actor"]["full_name"] for i in logs["items"] if i["actor"]}
    assert "Teacher" in actors_seen
    assert "Owner" not in actors_seen
    teacher_entry = next(i for i in logs["items"] if i["actor_id"] == str(actors.teacher_user.id))
    assert teacher_entry["actor"]["role_name"] == "Teacher"

    logins = (await client.get("/api/v1/login-history", headers=bearer(actors.admin))).json()
    users_seen = {i["user"]["full_name"] for i in logins["items"] if i["user"]}
    assert {"Admin", "Teacher"} <= users_seen
    assert "Owner" not in users_seen

    activity = (await client.get("/api/v1/activity/staff", headers=bearer(actors.admin))).json()
    by_name = {a["full_name"]: a for a in activity}
    assert "Owner" not in by_name
    assert by_name["Teacher"]["logins"] == 1
    assert by_name["Teacher"]["actions"] >= 1
    assert by_name["Teacher"]["last_login_at"] is not None

    # The owner sees everything, including their own actions.
    owner_logs = (await client.get("/api/v1/audit-logs", headers=bearer(actors.owner))).json()
    assert any(i["action"] == "student.create" for i in owner_logs["items"])


async def test_admin_does_not_see_other_branch_activity(
    client: AsyncClient,
    actors: Actors,
    make_user: MakeUser,
    other_branch: uuid.UUID,
) -> None:
    await make_user("far", role="Teacher", user_type=UserType.STAFF, branch_id=other_branch)
    await login(client, "far")
    logins = (await client.get("/api/v1/login-history", headers=bearer(actors.admin))).json()
    assert all(i["user"]["full_name"] != "Far" for i in logins["items"])
    activity = (await client.get("/api/v1/activity/staff", headers=bearer(actors.admin))).json()
    assert "Far" not in {a["full_name"] for a in activity}


async def test_teacher_cannot_view_activity(client: AsyncClient, actors: Actors) -> None:
    r = await client.get("/api/v1/activity/staff", headers=bearer(actors.teacher))
    assert r.status_code == 403


async def test_foreign_origin_rejected_on_cookie_endpoints(
    client: AsyncClient, actors: Actors
) -> None:
    evil = await client.post("/api/v1/auth/refresh", headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403
    assert evil.json()["error"]["code"] == "ORIGIN_NOT_ALLOWED"
    ok = await client.post("/api/v1/auth/logout", headers={"Origin": "http://localhost:5173"})
    assert ok.status_code == 204


async def test_security_headers(client: AsyncClient) -> None:
    r = await client.get("/api/v1/auth/me")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["x-request-id"]


async def test_common_password_rejected(client: AsyncClient, actors: Actors) -> None:
    r = await client.post(
        "/api/v1/auth/change-password",
        headers=bearer(actors.teacher),
        json={"current_password": PASSWORD, "new_password": "Password123"},
    )
    assert r.status_code == 400
    assert "too_common" in r.json()["error"]["details"]["problems"]


async def test_change_password_is_rate_limited(client: AsyncClient, actors: Actors) -> None:
    codes = []
    for _ in range(6):
        r = await client.post(
            "/api/v1/auth/change-password",
            headers=bearer(actors.teacher),
            json={"current_password": "guess-wrong-1", "new_password": "Whatever-new-9"},
        )
        codes.append(r.json()["error"]["code"])
    assert codes[:5] == ["INVALID_CURRENT_PASSWORD"] * 5
    assert codes[5] == "RATE_LIMITED"


async def test_search_wildcards_are_literal(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    await make_user("s_one", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    await make_user("sxone", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    r = (await client.get("/api/v1/students?search=s_one", headers=bearer(actors.admin))).json()
    assert [i["username"] for i in r["items"]] == ["s_one"]
