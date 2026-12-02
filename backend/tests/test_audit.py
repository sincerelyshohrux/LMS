import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.db import get_sessionmaker
from app.modules.audit.models import AuditLog
from tests.conftest import Actors, bearer


async def test_student_create_writes_audit_without_secrets(
    client: AsyncClient, actors: Actors, branch: uuid.UUID
) -> None:
    r = await client.post(
        "/api/v1/students",
        headers=bearer(actors.admin),
        json={"full_name": "Vali Aliyev", "phone": "+998 90 111 22 33"},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    password = body["generated_password"]
    assert body["user"]["phone"] == "+998901112233"
    assert body["user"]["user_type"] == "student"

    async with get_sessionmaker()() as session:
        entry = await session.scalar(select(AuditLog).where(AuditLog.action == "student.create"))
    assert entry is not None
    assert entry.actor_id == actors.admin_user.id
    assert entry.branch_id == branch
    assert entry.entity_id == body["user"]["id"]
    assert entry.request_id
    serialized = str(entry.changes)
    assert password not in serialized and "hash" not in serialized


async def test_password_reset_and_permission_changes_are_audited(
    client: AsyncClient, actors: Actors
) -> None:
    await client.post(
        f"/api/v1/staff/{actors.teacher_user.id}/reset-password", headers=bearer(actors.owner)
    )
    await client.put(
        f"/api/v1/staff/{actors.admin_user.id}/permissions",
        headers=bearer(actors.owner),
        json={"overrides": [{"code": "audit.view", "effect": "grant"}]},
    )
    logs = (await client.get("/api/v1/audit-logs", headers=bearer(actors.owner))).json()
    actions = {item["action"] for item in logs["items"]}
    assert {"password.reset", "permission.grant"} <= actions

    filtered = (
        await client.get("/api/v1/audit-logs?action=permission", headers=bearer(actors.owner))
    ).json()
    assert {i["action"] for i in filtered["items"]} == {"permission.grant"}


async def test_audit_log_is_append_only() -> None:
    async with get_sessionmaker()() as session:
        session.add(AuditLog(action="test.event", entity_type="test"))
        await session.commit()
        for statement in ("UPDATE audit_logs SET action = 'x'", "DELETE FROM audit_logs"):
            with pytest.raises(DBAPIError):
                await session.execute(text(statement))
            await session.rollback()


async def test_login_history_endpoint(client: AsyncClient, actors: Actors) -> None:
    await client.post("/api/v1/auth/login", json={"identifier": "admin", "password": "wrong"})
    r = await client.get("/api/v1/login-history?success=false", headers=bearer(actors.owner))
    assert r.status_code == 200
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["failure_reason"] == "invalid_credentials"
