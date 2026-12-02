import uuid

from httpx import AsyncClient
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.modules.access.models import UserType
from app.modules.audit.models import LoginHistory
from tests.conftest import PASSWORD, MakeUser, bearer, login

COOKIE = "lms_refresh"


async def test_login_with_username_and_phone(
    client: AsyncClient, make_user: MakeUser, branch: uuid.UUID
) -> None:
    await make_user(
        "ali", role="Teacher", user_type=UserType.STAFF, branch_id=branch, phone="+998901234567"
    )

    by_username = await client.post(
        "/api/v1/auth/login", json={"identifier": "ALI", "password": PASSWORD}
    )
    assert by_username.status_code == 200
    body = by_username.json()
    assert body["scope"] == "full"
    assert body["expires_in"] == 15 * 60
    assert COOKIE in by_username.cookies

    # Phone is normalized: spaces and missing "+" are accepted.
    by_phone = await client.post(
        "/api/v1/auth/login", json={"identifier": "998 90 123 45 67", "password": PASSWORD}
    )
    assert by_phone.status_code == 200

    me = await client.get("/api/v1/auth/me", headers=bearer(body["access_token"]))
    assert me.status_code == 200
    assert me.json()["username"] == "ali"
    assert "attendance.mark" in me.json()["permissions"]


async def test_wrong_password_and_unknown_user_look_the_same(
    client: AsyncClient, make_user: MakeUser, branch: uuid.UUID
) -> None:
    await make_user("ali", role="Teacher", user_type=UserType.STAFF, branch_id=branch)
    wrong = await client.post("/api/v1/auth/login", json={"identifier": "ali", "password": "x"})
    unknown = await client.post(
        "/api/v1/auth/login", json={"identifier": "nobody", "password": "x"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["code"] == unknown.json()["error"]["code"] == "INVALID_CREDENTIALS"


async def test_inactive_user_cannot_login(
    client: AsyncClient, make_user: MakeUser, branch: uuid.UUID
) -> None:
    user = await make_user("ali", role="Teacher", user_type=UserType.STAFF, branch_id=branch)
    async with get_sessionmaker()() as session:
        db_user = await session.get(type(user), user.id)
        assert db_user is not None
        db_user.is_active = False
        await session.commit()
    response = await client.post(
        "/api/v1/auth/login", json={"identifier": "ali", "password": PASSWORD}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"


async def test_lockout_after_five_failures_and_login_history(
    client: AsyncClient, make_user: MakeUser, branch: uuid.UUID
) -> None:
    await make_user("ali", role="Teacher", user_type=UserType.STAFF, branch_id=branch)
    for _ in range(5):
        r = await client.post("/api/v1/auth/login", json={"identifier": "ali", "password": "bad"})
        assert r.status_code == 401

    # Even the correct password is refused while locked.
    locked = await client.post(
        "/api/v1/auth/login", json={"identifier": "ali", "password": PASSWORD}
    )
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "ACCOUNT_LOCKED"
    assert int(locked.headers["Retry-After"]) > 0

    async with get_sessionmaker()() as session:
        rows = list(await session.scalars(select(LoginHistory).order_by(LoginHistory.id)))
    assert [r.failure_reason for r in rows] == ["invalid_credentials"] * 5 + ["locked"]
    assert all(not r.success for r in rows)


async def test_ip_rate_limit(client: AsyncClient, monkeypatch: object) -> None:
    settings = get_settings()
    original = settings.login_rate_per_ip_per_minute
    settings.login_rate_per_ip_per_minute = 3
    try:
        codes = [
            (
                await client.post(
                    "/api/v1/auth/login", json={"identifier": f"u{i}xx", "password": "x"}
                )
            ).json()["error"]["code"]
            for i in range(4)
        ]
    finally:
        settings.login_rate_per_ip_per_minute = original
    assert codes == ["INVALID_CREDENTIALS"] * 3 + ["RATE_LIMITED"]


async def test_refresh_rotation_and_reuse_detection(
    client: AsyncClient, make_user: MakeUser, branch: uuid.UUID
) -> None:
    await make_user("ali", role="Teacher", user_type=UserType.STAFF, branch_id=branch)
    await login(client, "ali")
    first_refresh = client.cookies[COOKIE]

    rotated = await client.post("/api/v1/auth/refresh")
    assert rotated.status_code == 200
    second_refresh = client.cookies[COOKIE]
    assert second_refresh != first_refresh

    # Replaying the old (already rotated) token revokes the whole family.
    client.cookies.set(COOKIE, first_refresh, path="/api/v1/auth")
    replay = await client.post("/api/v1/auth/refresh")
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "SESSION_REVOKED"

    client.cookies.set(COOKIE, second_refresh, path="/api/v1/auth")
    after = await client.post("/api/v1/auth/refresh")
    assert after.status_code == 401


async def test_logout_revokes_refresh_token(
    client: AsyncClient, make_user: MakeUser, branch: uuid.UUID
) -> None:
    await make_user("ali", role="Teacher", user_type=UserType.STAFF, branch_id=branch)
    await login(client, "ali")
    refresh_token = client.cookies[COOKIE]
    assert (await client.post("/api/v1/auth/logout")).status_code == 204

    client.cookies.set(COOKIE, refresh_token, path="/api/v1/auth")
    response = await client.post("/api/v1/auth/refresh")
    assert response.status_code == 401


async def test_unauthenticated_and_expired_tokens(client: AsyncClient) -> None:
    missing = await client.get("/api/v1/auth/me")
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "NOT_AUTHENTICATED"

    garbage = await client.get("/api/v1/auth/me", headers=bearer("not-a-jwt"))
    assert garbage.json()["error"]["code"] == "TOKEN_INVALID"


async def test_validation_error_format_does_not_echo_password(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/login", json={"identifier": "ab", "password": "secret-value-1"}
    )
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert "secret-value-1" not in response.text
