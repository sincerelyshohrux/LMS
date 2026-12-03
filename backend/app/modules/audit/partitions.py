"""Monthly partitions of audit_logs and login_history: creation ahead of time and retention.

Each table is RANGE partitioned on created_at by UTC month (`audit_logs_p2026_12`) plus a
DEFAULT partition. The worker keeps AUDIT_PARTITIONS_AHEAD future months ready; if it ever
falls behind, inserts land in the default partition and the next run moves them into
proper month partitions. Rows are never updated or deleted (the append-only trigger);
retention drops whole months older than the configured window and records that in the
audit log itself.
"""

import logging
import re
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.config import get_settings

logger = logging.getLogger(__name__)

TABLES = ("audit_logs", "login_history")
_LOCK_KEY = 0x4C4D5341  # serialises maintenance runs across workers


def _add_months(year: int, month: int, n: int) -> tuple[int, int]:
    total = year * 12 + month - 1 + n
    return total // 12, total % 12 + 1


def partition_name(table: str, year: int, month: int) -> str:
    return f"{table}_p{year:04d}_{month:02d}"


def _bounds(year: int, month: int) -> tuple[str, str]:
    end_year, end_month = _add_months(year, month, 1)
    return (
        f"{year:04d}-{month:02d}-01 00:00:00+00",
        f"{end_year:04d}-{end_month:02d}-01 00:00:00+00",
    )


async def month_partitions(session: AsyncSession, table: str) -> dict[tuple[int, int], str]:
    """Existing month partitions of `table` as {(year, month): name}."""
    rows = await session.execute(
        text(
            "SELECT c.relname FROM pg_inherits i "
            "JOIN pg_class c ON c.oid = i.inhrelid JOIN pg_class p ON p.oid = i.inhparent "
            "WHERE p.relname = :table"
        ),
        {"table": table},
    )
    pattern = re.compile(rf"^{table}_p(\d{{4}})_(\d{{2}})$")
    found: dict[tuple[int, int], str] = {}
    for (name,) in rows:
        if match := pattern.match(name):
            found[(int(match[1]), int(match[2]))] = name
    return found


async def _create_month(session: AsyncSession, table: str, year: int, month: int) -> str:
    name = partition_name(table, year, month)
    start, end = _bounds(year, month)
    await session.execute(
        text(f"CREATE TABLE {name} PARTITION OF {table} FOR VALUES FROM ('{start}') TO ('{end}')")
    )
    return name


async def _rescue_default(
    session: AsyncSession, table: str, existing: dict[tuple[int, int], str]
) -> list[str]:
    """Move rows that fell into the default partition into their month partitions.

    A month partition cannot be created while the default holds rows of that month, so the
    default is detached, the months are created, the rows are re-inserted through the
    parent (keeping their ids) and the old default is dropped. No row is updated or deleted.
    """
    months = await session.execute(
        text(
            f"SELECT DISTINCT extract(year FROM created_at AT TIME ZONE 'UTC')::int, "
            f"extract(month FROM created_at AT TIME ZONE 'UTC')::int FROM {table}_default"
        )
    )
    wanted = sorted({(int(y), int(m)) for y, m in months} - existing.keys())
    if not wanted:
        return []
    default = f"{table}_default"
    await session.execute(text(f"ALTER TABLE {table} DETACH PARTITION {default}"))
    await session.execute(text(f"ALTER TABLE {default} RENAME TO {default}_old"))
    created = [await _create_month(session, table, y, m) for y, m in wanted]
    await session.execute(text(f"CREATE TABLE {default} PARTITION OF {table} DEFAULT"))
    await session.execute(text(f"INSERT INTO {table} SELECT * FROM {default}_old"))
    await session.execute(text(f"DROP TABLE {default}_old"))
    logger.warning(
        "moved audit rows out of the default partition", extra={"table": table, "months": created}
    )
    return created


async def ensure_partitions(session: AsyncSession, now: datetime | None = None) -> list[str]:
    """Create the current and the next AUDIT_PARTITIONS_AHEAD months. Returns new names."""
    now = now or datetime.now(UTC)
    ahead = get_settings().audit_partitions_ahead
    await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _LOCK_KEY})
    created: list[str] = []
    for table in TABLES:
        existing = await month_partitions(session, table)
        created += await _rescue_default(session, table, existing)
        existing = await month_partitions(session, table)
        for n in range(ahead + 1):
            year, month = _add_months(now.year, now.month, n)
            if (year, month) not in existing:
                created.append(await _create_month(session, table, year, month))
    await session.commit()
    if created:
        logger.info("created audit partitions", extra={"partitions": created})
    return created


async def apply_retention(session: AsyncSession, now: datetime | None = None) -> list[str]:
    """Drop month partitions older than the retention window. Returns the dropped names.

    AUDIT_RETENTION_MONTHS / LOGIN_HISTORY_RETENTION_MONTHS = N keeps the current month and
    the N months before it; 0 keeps everything.
    """
    now = now or datetime.now(UTC)
    settings = get_settings()
    windows = {
        "audit_logs": settings.audit_retention_months,
        "login_history": settings.login_history_retention_months,
    }
    await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _LOCK_KEY})
    dropped: list[str] = []
    for table, months in windows.items():
        if months <= 0:
            continue
        cutoff = _add_months(now.year, now.month, -months)
        for ym, name in sorted((await month_partitions(session, table)).items()):
            if ym < cutoff:
                await session.execute(text(f"DROP TABLE {name}"))
                dropped.append(name)
    if dropped:
        record_audit(
            session,
            actor_id=None,
            action="audit.retention",
            entity_type="audit_partition",
            changes={
                "dropped": dropped,
                "audit_months": windows["audit_logs"],
                "login_months": windows["login_history"],
            },
        )
    await session.commit()
    if dropped:
        logger.info("dropped expired audit partitions", extra={"partitions": dropped})
    return dropped
