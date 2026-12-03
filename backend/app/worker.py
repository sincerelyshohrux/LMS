"""ARQ background worker.  Run with:  arq app.worker.WorkerSettings"""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar

from arq import cron
from arq.connections import RedisSettings
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.db import dispose_engine, get_sessionmaker
from app.core.logging import configure_logging
from app.modules.auth.models import RefreshToken
from app.modules.media.service import purge_stale_uploads
from app.modules.media.storage import get_storage
from app.modules.payments.service import generate_current_month

logger = logging.getLogger(__name__)


async def purge_expired_refresh_tokens(_: dict[str, Any]) -> int:
    """Delete refresh tokens that expired more than a day ago."""
    cutoff = datetime.now(UTC) - timedelta(days=1)
    async with get_sessionmaker()() as session:
        result = await session.execute(delete(RefreshToken).where(RefreshToken.expires_at < cutoff))
        await session.commit()
    deleted = int(getattr(result, "rowcount", 0) or 0)
    logger.info("purged expired refresh tokens", extra={"deleted": deleted})
    return deleted


async def purge_stale_media(_: dict[str, Any]) -> int:
    """Delete unfinished uploads older than MEDIA_PENDING_TTL_HOURS, objects included."""
    async with get_sessionmaker()() as session:
        deleted = await purge_stale_uploads(session, get_storage())
    logger.info("purged stale uploads", extra={"deleted": deleted})
    return deleted


async def issue_monthly_invoices(_: dict[str, Any]) -> int:
    """Issue this month's invoices. Idempotent, so it also runs daily to catch up."""
    async with get_sessionmaker()() as session:
        created = await generate_current_month(session)
    logger.info("issued monthly invoices", extra={"created": created})
    return created


async def startup(_: dict[str, Any]) -> None:
    configure_logging(get_settings().log_level)


async def shutdown(_: dict[str, Any]) -> None:
    await dispose_engine()


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    functions: ClassVar[list[Any]] = [
        purge_expired_refresh_tokens,
        purge_stale_media,
        issue_monthly_invoices,
    ]
    cron_jobs: ClassVar[list[Any]] = [
        cron(purge_expired_refresh_tokens, hour={3}, minute={0}),  # type: ignore[arg-type]
        cron(purge_stale_media, minute={15}),  # type: ignore[arg-type]  # hourly
        # 01:30 UTC = 06:30 Tashkent, daily: the 1st issues the month, later runs catch up.
        cron(issue_monthly_invoices, hour={1}, minute={30}),  # type: ignore[arg-type]
    ]
    on_startup = startup
    on_shutdown = shutdown
