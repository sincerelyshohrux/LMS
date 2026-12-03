"""ARQ background worker.  Run with:  arq app.worker.WorkerSettings"""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar

from arq import cron, func
from arq.connections import RedisSettings
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.db import dispose_engine, get_sessionmaker
from app.core.logging import configure_logging
from app.core.redis import VIDEO_QUEUE
from app.modules.audit.partitions import apply_retention, ensure_partitions
from app.modules.auth.models import RefreshToken
from app.modules.media.service import purge_stale_uploads
from app.modules.media.storage import get_storage
from app.modules.media.video import VIDEO_JOB, process_video, sweep_videos
from app.modules.notifications.service import purge_old
from app.modules.payments.reminders import run_daily as run_payment_reminders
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


async def send_payment_reminders(_: dict[str, Any]) -> int:
    """Remind students who owe money (only when switched on in the payment settings)."""
    async with get_sessionmaker()() as session:
        sent = await run_payment_reminders(session)
    if sent:
        logger.info("sent payment reminders", extra={"students": sent})
    return sent


async def sweep_video_queue(_: dict[str, Any]) -> int:
    """Re-enqueue queued lesson videos and rescue ones left behind by a crashed worker."""
    async with get_sessionmaker()() as session:
        enqueued = await sweep_videos(session)
    if enqueued:
        logger.info("enqueued videos", extra={"enqueued": enqueued})
    return enqueued


async def transcode_video(_: dict[str, Any], media_id: str) -> str:
    return await process_video(uuid.UUID(media_id), get_storage())


async def maintain_audit_partitions(_: dict[str, Any]) -> dict[str, list[str]]:
    """Create upcoming monthly audit partitions, then drop months past retention."""
    async with get_sessionmaker()() as session:
        created = await ensure_partitions(session)
        dropped = await apply_retention(session)
    return {"created": created, "dropped": dropped}


async def purge_old_notifications(_: dict[str, Any]) -> int:
    async with get_sessionmaker()() as session:
        return await purge_old(session)


async def startup(_: dict[str, Any]) -> None:
    configure_logging(get_settings().log_level)


async def housekeeping_startup(ctx: dict[str, Any]) -> None:
    await startup(ctx)
    try:
        # Partitions must exist before the month starts; do not wait for the nightly run.
        async with get_sessionmaker()() as session:
            await ensure_partitions(session)
    except Exception:
        logger.exception("could not prepare audit partitions")


async def shutdown(_: dict[str, Any]) -> None:
    await dispose_engine()


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    functions: ClassVar[list[Any]] = [
        purge_expired_refresh_tokens,
        purge_stale_media,
        issue_monthly_invoices,
        sweep_video_queue,
        maintain_audit_partitions,
        purge_old_notifications,
    ]
    cron_jobs: ClassVar[list[Any]] = [
        cron(purge_expired_refresh_tokens, hour={3}, minute={0}),  # type: ignore[arg-type]
        cron(purge_stale_media, minute={15}),  # type: ignore[arg-type]  # hourly
        # 01:30 UTC = 06:30 Tashkent, daily: the 1st issues the month, later runs catch up.
        cron(issue_monthly_invoices, hour={1}, minute={30}),  # type: ignore[arg-type]
        cron(sweep_video_queue, minute=set(range(0, 60, 10))),  # type: ignore[arg-type]
        cron(maintain_audit_partitions, hour={2}, minute={30}),  # type: ignore[arg-type]
        cron(purge_old_notifications, hour={3}, minute={30}),  # type: ignore[arg-type]
        # 09:00 Tashkent, after the day's invoices exist.
        cron(send_payment_reminders, hour={4}, minute={0}),  # type: ignore[arg-type]
    ]
    on_startup = housekeeping_startup
    on_shutdown = shutdown


class VideoWorkerSettings:
    """Transcoding worker: run with  arq app.worker.VideoWorkerSettings  (needs ffmpeg)."""

    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    queue_name = VIDEO_QUEUE
    functions: ClassVar[list[Any]] = [
        # keep_result=0 frees the job id at once, so a retry can be enqueued again.
        func(
            transcode_video,  # type: ignore[arg-type]
            name=VIDEO_JOB,
            timeout=get_settings().media_transcode_timeout_seconds + 300,
            keep_result=0,
            max_tries=1,
        ),
    ]
    max_jobs = get_settings().media_transcode_concurrency
    on_startup = startup
    on_shutdown = shutdown
