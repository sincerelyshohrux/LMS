"""First-login password change, student restrictions, resets and token_version."""

import uuid

from httpx import AsyncClient

from app.modules.access.models import UserType
from tests.conftest import PASSWORD, Actors, MakeUser, bearer, login


async def _create_staff(client: AsyncClient, owner_token: str, branch: uuid.UUID) -> dict:  # type: ignore[type-arg]
    roles = (await client.get("/api/v1/roles", headers=bearer(owner_token))).json()
    teacher_role = next(r for r in roles if r["name"] == "Teacher")
    response = await client.post(
        "/api/v1/staff",
        headers=bearer(owner_token),
        json={
            "full_name": "New Teacher",
            "username": "newt",
            "branch_id": str(branch),
            "role_id": teacher_role["id"],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


async def test_first_login_requires_password_change(
    client: AsyncClient, actors: Actors, branch: uuid.UUID
) -> None:
    created = await _create_staff(client, actors.owner, branch)
    generated = created["generated_password"]
    assert generated and created["user"]["must_change_password"] is True

    login_resp = await client.post(
        "/api/v1/auth/login", json={"identifier": "newt", "password": generated}
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["scope"] == "password_change"
    assert "lms_refresh" not in login_resp.cookies  # limited token has no refresh token
    limited = login_resp.json()["access_token"]

    # Limited token works nowhere else.
    for method, url in (("GET", "/api/v1/auth/me"), ("GET", "/api/v1/students")):
        r = await client.request(method, url, headers=bearer(limited))
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "PASSWORD_CHANGE_REQUIRED"

    weak = await client.post(
        "/api/v1/auth/change-password",
        headers=bearer(limited),
        json={"current_password": generated, "new_password": "short"},
    )
    assert weak.status_code == 400
    assert weak.json()["error"]["code"] == "PASSWORD_TOO_WEAK"

    changed = await client.post(
        "/api/v1/auth/change-password",
        headers=bearer(limited),
        json={"current_password": generated, "new_password": "My-new-pass-42"},
    )
    assert changed.status_code == 200
    assert changed.json()["scope"] == "full"
    full = changed.json()["access_token"]
    assert (await client.get("/api/v1/auth/me", headers=bearer(full))).status_code == 200

    # The limited token is dead (token_version changed) and the new password works.
    assert (await client.get("/api/v1/auth/me", headers=bearer(limited))).status_code == 401
    relogin = await client.post(
        "/api/v1/auth/login", json={"identifier": "newt", "password": "My-new-pass-42"}
    )
    assert relogin.json()["scope"] == "full"


async def test_student_cannot_change_password(
    client: AsyncClient, make_user: MakeUser, branch: uuid.UUID
) -> None:
    await make_user("stud", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    token = await login(client, "stud")
    response = await client.post(
        "/api/v1/auth/change-password",
        headers=bearer(token),
        json={"current_password": PASSWORD, "new_password": "Another-pass-99"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PASSWORD_CHANGE_NOT_ALLOWED"


async def test_student_reset_shows_password_once_and_kills_sessions(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    student = await make_user("stud", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    student_token = await login(client, "stud")

    reset = await client.post(
        f"/api/v1/students/{student.id}/reset-password", headers=bearer(actors.admin)
    )
    assert reset.status_code == 200
    new_password = reset.json()["generated_password"]
    assert new_password

    # Old tokens are invalid (token_version bumped).
    old = await client.get("/api/v1/auth/me", headers=bearer(student_token))
    assert old.status_code == 401
    # Student logs in with the new password and is NOT forced to change it.
    resp = await client.post(
        "/api/v1/auth/login", json={"identifier": "stud", "password": new_password}
    )
    assert resp.json()["scope"] == "full"

    # The password is never retrievable again.
    detail = await client.get(f"/api/v1/students/{student.id}", headers=bearer(actors.admin))
    assert new_password not in detail.text


async def test_staff_reset_forces_password_change(client: AsyncClient, actors: Actors) -> None:
    reset = await client.post(
        f"/api/v1/staff/{actors.teacher_user.id}/reset-password", headers=bearer(actors.admin)
    )
    assert reset.status_code == 200
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "teacher", "password": reset.json()["generated_password"]},
    )
    assert login_resp.json()["scope"] == "password_change"
    # Teacher's earlier session was invalidated.
    assert (await client.get("/api/v1/auth/me", headers=bearer(actors.teacher))).status_code == 401


async def test_deactivation_invalidates_tokens(client: AsyncClient, actors: Actors) -> None:
    r = await client.post(
        f"/api/v1/staff/{actors.teacher_user.id}/deactivate", headers=bearer(actors.admin)
    )
    assert r.status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=bearer(actors.teacher))).status_code == 401


async def test_own_password_change_logs_out_other_sessions(
    client: AsyncClient, actors: Actors
) -> None:
    second_session = await login(client, "teacher")
    r = await client.post(
        "/api/v1/auth/change-password",
        headers=bearer(actors.teacher),
        json={"current_password": PASSWORD, "new_password": "Changed-pass-77"},
    )
    assert r.status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=bearer(second_session))).status_code == 401
