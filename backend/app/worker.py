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


async def startup(_: dict[str, Any]) -> None:
    configure_logging(get_settings().log_level)


async def shutdown(_: dict[str, Any]) -> None:
    await dispose_engine()


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    functions: ClassVar[list[Any]] = [purge_expired_refresh_tokens]
    cron_jobs: ClassVar[list[Any]] = [
        cron(purge_expired_refresh_tokens, hour={3}, minute={0})  # type: ignore[arg-type]
    ]
    on_startup = startup
    on_shutdown = shutdown
