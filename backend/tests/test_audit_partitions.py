"""Phase 11: monthly partitions of the audit tables, rescue from the default partition and
retention by dropping whole months."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.modules.audit.models import AuditLog
from app.modules.audit.partitions import (
    apply_retention,
    ensure_partitions,
    month_partitions,
    partition_name,
)


async def _insert_audit(created_at: str) -> int:
    async with get_sessionmaker()() as session:
        row_id = await session.scalar(
            text(
                "INSERT INTO audit_logs (action, entity_type, created_at) "
                "VALUES ('test.old', 'test', :at) RETURNING id"
            ),
            {"at": datetime.fromisoformat(created_at)},
        )
        await session.commit()
    assert row_id is not None
    return int(row_id)


async def _count(sql: str) -> int:
    async with get_sessionmaker()() as session:
        return int(await session.scalar(text(sql)) or 0)


async def test_upcoming_months_exist_and_stay_append_only() -> None:
    now = datetime.now(UTC)
    async with get_sessionmaker()() as session:
        assert await ensure_partitions(session) == []  # the migration prepared them
        for table in ("audit_logs", "login_history"):
            months = await month_partitions(session, table)
            year, month = now.year, now.month
            for _ in range(get_settings().audit_partitions_ahead + 1):
                assert (year, month) in months, (table, year, month)
                year, month = (year + 1, 1) if month == 12 else (year, month + 1)

    await _insert_audit(now.isoformat())
    current = partition_name("audit_logs", now.year, now.month)
    assert await _count(f"SELECT count(*) FROM {current}") == 1
    # The append-only trigger is cloned onto every partition.
    async with get_sessionmaker()() as session:
        with pytest.raises(DBAPIError, match="append-only"):
            await session.execute(text(f"UPDATE {current} SET action = 'tampered'"))
        await session.rollback()
        with pytest.raises(DBAPIError, match="append-only"):
            await session.execute(text("DELETE FROM audit_logs"))


async def test_default_partition_rescue_and_retention(monkeypatch: pytest.MonkeyPatch) -> None:
    old_id = await _insert_audit("2020-01-15T10:00:00+00:00")
    future_id = await _insert_audit("2031-06-15T10:00:00+00:00")
    assert await _count("SELECT count(*) FROM audit_logs_default") == 2

    async with get_sessionmaker()() as session:
        created = await ensure_partitions(session)
    assert {"audit_logs_p2020_01", "audit_logs_p2031_06"} <= set(created)
    assert await _count("SELECT count(*) FROM audit_logs_default") == 0
    assert await _count(f"SELECT count(*) FROM audit_logs_p2020_01 WHERE id = {old_id}") == 1
    assert await _count(f"SELECT count(*) FROM audit_logs_p2031_06 WHERE id = {future_id}") == 1
    # The rebuilt default partition got the append-only trigger again.
    triggers = await _count(
        "SELECT count(*) FROM pg_trigger WHERE tgrelid = 'audit_logs_default'::regclass "
        "AND tgname = 'audit_logs_append_only'"
    )
    assert triggers == 1

    # Retention 0 keeps everything.
    monkeypatch.setattr(get_settings(), "audit_retention_months", 0)
    monkeypatch.setattr(get_settings(), "login_history_retention_months", 0)
    async with get_sessionmaker()() as session:
        assert await apply_retention(session) == []

    monkeypatch.setattr(get_settings(), "audit_retention_months", 24)
    async with get_sessionmaker()() as session:
        dropped = await apply_retention(session)
        months = await month_partitions(session, "audit_logs")
    assert "audit_logs_p2020_01" in dropped
    assert (2020, 1) not in months and (2031, 6) in months
    now = datetime.now(UTC)
    assert (now.year, now.month) in months
    assert await _count(f"SELECT count(*) FROM audit_logs WHERE id = {old_id}") == 0

    async with get_sessionmaker()() as session:
        entry = await session.scalar(select(AuditLog).where(AuditLog.action == "audit.retention"))
    assert entry is not None and entry.actor_id is None
    assert entry.changes is not None and "audit_logs_p2020_01" in entry.changes["dropped"]


async def test_login_history_retention(monkeypatch: pytest.MonkeyPatch) -> None:
    async with get_sessionmaker()() as session:
        await session.execute(
            text(
                "INSERT INTO login_history (attempted_identifier, success, created_at) "
                "VALUES ('old', false, '2019-03-02T00:00:00+00:00')"
            )
        )
        await session.commit()
        await ensure_partitions(session)
    monkeypatch.setattr(get_settings(), "audit_retention_months", 0)
    async with get_sessionmaker()() as session:
        dropped = await apply_retention(session)
    assert dropped == ["login_history_p2019_03"]
    assert (
        await _count("SELECT count(*) FROM login_history WHERE attempted_identifier = 'old'") == 0
    )
