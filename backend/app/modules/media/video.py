"""Background HLS processing of lesson videos (SPEC: Media, later phase).

States on MediaFile.video_status: queued -> processing -> done, or back to queued after a
failure until MEDIA_TRANSCODE_MAX_ATTEMPTS, then failed. The original upload keeps
playing until HLS is done, so processing never blocks a lesson.

Jobs run on their own ARQ queue (VIDEO_QUEUE) with a dedicated worker, because one video
can take far longer than the short housekeeping jobs. A sweeper re-enqueues queued videos
and rescues ones a crashed worker left in `processing`.
"""

import logging
import shutil
import tempfile
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import case, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.core.redis import VIDEO_QUEUE, get_job_pool
from app.modules.media import transcode
from app.modules.media.models import MediaFile, MediaPurpose, MediaStatus, VideoStatus
from app.modules.media.storage import Storage

logger = logging.getLogger(__name__)

VIDEO_JOB = "transcode_video"
_CONTENT_TYPES = {
    ".m3u8": "application/vnd.apple.mpegurl",
    ".ts": "video/mp2t",
    ".jpg": "image/jpeg",
}


def hls_prefix(media: MediaFile | str) -> str:
    key = media if isinstance(media, str) else media.key
    return f"hls/{key}/"


def wants_processing(media: MediaFile) -> bool:
    return get_settings().media_transcode_enabled and media.purpose == MediaPurpose.LESSON_VIDEO


async def enqueue_video(media_id: uuid.UUID) -> None:
    """Best effort: if Redis is down the sweeper enqueues the video later."""
    try:
        pool = await get_job_pool()
        await pool.enqueue_job(
            VIDEO_JOB, str(media_id), _job_id=f"video:{media_id}", _queue_name=VIDEO_QUEUE
        )
    except Exception:
        logger.warning("could not enqueue video processing", extra={"media_id": str(media_id)})


async def _claim(media_id: uuid.UUID) -> tuple[str, int] | None:
    async with get_sessionmaker()() as session:
        row = (
            await session.execute(
                update(MediaFile)
                .where(
                    MediaFile.id == media_id,
                    MediaFile.status == MediaStatus.READY,
                    MediaFile.video_status == VideoStatus.QUEUED,
                )
                .values(
                    video_status=VideoStatus.PROCESSING,
                    video_attempts=MediaFile.video_attempts + 1,
                    video_started_at=datetime.now(UTC),
                    video_error=None,
                )
                .returning(MediaFile.key, MediaFile.video_attempts)
            )
        ).first()
        await session.commit()
    return (row[0], row[1]) if row else None


async def _finish(media_id: uuid.UUID, **values: object) -> None:
    async with get_sessionmaker()() as session:
        await session.execute(
            update(MediaFile)
            .where(MediaFile.id == media_id, MediaFile.video_status == VideoStatus.PROCESSING)
            .values(**values)
        )
        await session.commit()


async def _encode_all(storage: Storage, key: str, work: Path) -> dict[str, object]:
    source = work / "source"
    await storage.download_to(key, str(source))
    info = await transcode.probe(source)
    renditions = transcode.plan_renditions(info)
    out = work / "out"
    for rendition in renditions:
        await transcode.encode(source, out / rendition.name, rendition)
    await transcode.poster(source, out / "poster.jpg", info.duration)

    prefix = hls_prefix(key)
    await storage.delete_prefix(prefix)  # leftovers of an earlier attempt
    for path in sorted(p for p in out.rglob("*") if p.is_file()):
        content_type = _CONTENT_TYPES.get(path.suffix)
        if content_type is None:
            continue
        await storage.upload_from(
            str(path), prefix + path.relative_to(out).as_posix(), content_type
        )
    return {
        "hls_renditions": [
            {"name": r.name, "width": r.width, "height": r.height, "bandwidth": r.bandwidth}
            for r in renditions
        ],
        "thumbnail_key": f"{prefix}poster.jpg",
        "duration_seconds": round(info.duration, 2),
    }


async def process_video(media_id: uuid.UUID, storage: Storage) -> str:
    """Transcode one queued video. Returns done / retry / failed / skipped."""
    claimed = await _claim(media_id)
    if claimed is None:
        return "skipped"  # already handled, deleted or not queued
    key, attempts = claimed
    work = Path(tempfile.mkdtemp(prefix="lms-video-"))
    try:
        result = await _encode_all(storage, key, work)
    except Exception as exc:
        error = str(exc) if isinstance(exc, transcode.TranscodeError) else type(exc).__name__
        final = attempts >= get_settings().media_transcode_max_attempts
        logger.warning(
            "video processing failed",
            extra={"media_id": str(media_id), "attempt": attempts, "error": error},
        )
        try:
            await storage.delete_prefix(hls_prefix(key))
        except Exception:
            logger.warning(
                "could not clean up partial HLS output", extra={"media_id": str(media_id)}
            )
        await _finish(
            media_id,
            video_status=VideoStatus.FAILED if final else VideoStatus.QUEUED,
            video_error=error[:255],
        )
        return "failed" if final else "retry"
    finally:
        shutil.rmtree(work, ignore_errors=True)
    await _finish(media_id, video_status=VideoStatus.DONE, video_error=None, **result)
    logger.info("video processed", extra={"media_id": str(media_id)})
    return "done"


async def sweep_videos(session: AsyncSession) -> int:
    """Rescue interrupted jobs and (re-)enqueue queued videos. Returns how many were enqueued."""
    settings = get_settings()
    now = datetime.now(UTC)
    stalled = now - timedelta(seconds=settings.media_transcode_timeout_seconds + 600)
    await session.execute(
        update(MediaFile)
        .where(
            MediaFile.video_status == VideoStatus.PROCESSING,
            MediaFile.video_started_at < stalled,
        )
        .values(
            video_status=case(
                (
                    MediaFile.video_attempts >= settings.media_transcode_max_attempts,
                    VideoStatus.FAILED,
                ),
                else_=VideoStatus.QUEUED,
            ),
            video_error="Processing was interrupted",
        )
    )
    await session.commit()
    # Fresh uploads are enqueued right away; retries wait a little (natural backoff).
    ids = list(
        await session.scalars(
            select(MediaFile.id)
            .where(
                MediaFile.video_status == VideoStatus.QUEUED,
                MediaFile.updated_at < now - timedelta(minutes=2),
            )
            .order_by(MediaFile.updated_at)
            .limit(100)
        )
    )
    for media_id in ids:
        await enqueue_video(media_id)
    return len(ids)
