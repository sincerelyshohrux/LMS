"""Security hardening: every route needs a token, body size limit, production guards."""

import re
from typing import Any

import pytest
from httpx import AsyncClient
from pydantic import ValidationError

from app.core.config import Settings

# Endpoints that work without an access token, on purpose.
PUBLIC = {
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/refresh"),
    ("POST", "/api/v1/auth/logout"),
    ("POST", "/api/v1/auth/change-password"),  # takes the limited password-change token
    ("GET", "/api/v1/health"),
    ("GET", "/api/v1/certificates/verify/{code}"),
    ("POST", "/api/v1/client-errors"),  # same-origin, rate-limited, see test_monitoring
}


def _sample(path: str) -> str:
    """Fill path parameters with a well-formed value (uuid or short text)."""
    return re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000000", path)


async def test_every_route_requires_a_token(client: AsyncClient) -> None:
    from app.main import create_app

    paths: dict[str, dict[str, Any]] = create_app().openapi()["paths"]
    checked = 0
    open_routes: list[str] = []
    for path, operations in paths.items():
        for method in operations:
            if (method.upper(), path) in PUBLIC:
                continue
            checked += 1
            r = await client.request(method.upper(), _sample(path), json={})
            if r.status_code != 401:
                open_routes.append(f"{method.upper()} {path} -> {r.status_code}")
    assert checked > 100
    assert open_routes == []


async def test_large_body_is_rejected(client: AsyncClient) -> None:
    body = b'{"identifier": "' + b"a" * (3 * 1024 * 1024) + b'", "password": "x"}'
    r = await client.post(
        "/api/v1/auth/login", content=body, headers={"content-type": "application/json"}
    )
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
    assert r.headers["x-content-type-options"] == "nosniff"


def _prod(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "env": "production",
        "refresh_cookie_secure": True,
        "jwt_secret": "Zq8v1Lr4Xw0pK7sN2bYt6Hc9Fm3Dg5Ja",
        "database_url": "postgresql+asyncpg://lms:Str0ng-Pass@db:5432/lms",
        "s3_access_key": "prod-key",
        "s3_secret_key": "prod-secret-value",
        "cors_origins": ["https://lms.example.uz"],
    } | overrides
    return Settings(**values)


def test_production_settings_guards() -> None:
    assert _prod().env == "production"
    for bad in (
        {"jwt_secret": "change-me-change-me-change-me-change-me"},
        {"jwt_secret": "a" * 40},
        {"database_url": "postgresql+asyncpg://lms:lms@db:5432/lms"},
        {"s3_secret_key": "lms-local-secret"},
        {"cors_origins": ["http://lms.example.uz"]},
        {"refresh_cookie_secure": False},
    ):
        with pytest.raises(ValidationError, match="Unsafe production settings"):
            _prod(**bad)
