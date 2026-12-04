"""Uploads, verification, signed downloads and lesson media (SPEC: Media).

Flow: the API registers a pending MediaFile and hands out presigned PUT URLs; the browser
uploads straight to storage; `complete` checks the stored object (size, type, magic
bytes) before the file becomes `ready`. Downloads are short-lived signed GET URLs, given
only after an access check. Out-of-reach files answer 404, never 403.
"""

import logging
import math
import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import NoReturn
from urllib.parse import quote

from botocore.exceptions import ClientError
from sqlalchemy import exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.config import get_settings
from app.core.errors import BadRequest, Conflict, Forbidden, NotFound
from app.core.permissions import Principal
from app.core.scope import group_scope_condition
from app.modules.academics.groups import _active_group_ids, _visible_lesson, assert_student
from app.modules.academics.models import Group, Lesson, LessonRelease
from app.modules.assignments.models import (
    Assignment,
    AssignmentAttachment,
    Submission,
    SubmissionFile,
)
from app.modules.media import video
from app.modules.media.models import (
    LessonMaterial,
    MediaFile,
    MediaPurpose,
    MediaStatus,
    VideoStatus,
)
from app.modules.media.schemas import (
    LessonMedia,
    MediaOut,
    Playback,
    SignedUrl,
    UploadComplete,
    UploadCreate,
    UploadCreated,
    UploadInstructions,
    UploadPart,
)
from app.modules.media.storage import Storage
from app.modules.media.transcode import master_playlist

logger = logging.getLogger(__name__)

MAX_MATERIALS_PER_LESSON = 20

# Leading bytes each allowed type must start with. Office formats are ZIP containers.
_ZIP = (b"PK\x03\x04",)
_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "application/pdf": (b"%PDF-",),
    "application/zip": _ZIP,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": _ZIP,
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": _ZIP,
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": _ZIP,
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "video/webm": (b"\x1a\x45\xdf\xa3",),
}


def _looks_like(mime_type: str, head: bytes) -> bool:
    if mime_type == "video/mp4":
        return len(head) >= 8 and head[4:8] == b"ftyp"
    if mime_type == "image/webp":
        return len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    signatures = _SIGNATURES.get(mime_type)
    return signatures is None or any(head.startswith(sig) for sig in signatures)


def _rules(purpose: str) -> tuple[list[str], int]:
    settings = get_settings()
    if purpose == MediaPurpose.LESSON_VIDEO:
        return settings.media_video_types, settings.media_video_max_bytes
    if purpose in (MediaPurpose.REWARD_IMAGE, MediaPurpose.CERTIFICATE_IMAGE):
        return settings.media_image_types, settings.media_image_max_bytes
    return settings.media_material_types, settings.media_material_max_bytes


def _not_found() -> NotFound:
    return NotFound("MEDIA_NOT_FOUND", "File not found")


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------


async def create_upload(
    session: AsyncSession, storage: Storage, principal: Principal, data: UploadCreate
) -> UploadCreated:
    settings = get_settings()
    # Students upload only their own submission files; staff need media.upload for the rest.
    if principal.user.is_student != (data.purpose == "submission_file"):
        raise Forbidden("PERMISSION_DENIED", "You cannot upload this kind of file")
    # Prize pictures belong to whoever runs the rewards shop, the centre's licence picture
    # on certificates to whoever manages certificates; not to course authors.
    needed = {"reward_image": "reward.manage", "certificate_image": "certificate.manage"}.get(
        data.purpose, "media.upload"
    )
    if not principal.user.is_student and not principal.has(needed):
        raise Forbidden("PERMISSION_DENIED", f"Missing permission: {needed}")
    allowed, max_bytes = _rules(data.purpose)
    if data.mime_type not in allowed:
        raise BadRequest(
            "MEDIA_TYPE_NOT_ALLOWED", "This file type is not allowed", details={"allowed": allowed}
        )
    if data.size > max_bytes:
        raise BadRequest(
            "MEDIA_TOO_LARGE", "The file is too large", details={"max_bytes": max_bytes}
        )

    media = MediaFile(
        key=uuid.uuid4().hex,
        original_name=data.filename,
        mime_type=data.mime_type,
        size=data.size,
        purpose=data.purpose,
        status=MediaStatus.PENDING,
        uploaded_by=principal.id,
    )
    ttl = settings.media_upload_url_ttl_seconds
    expires_at = datetime.now(UTC) + timedelta(seconds=ttl)

    if data.size > settings.media_multipart_threshold_bytes:
        part_size = settings.media_part_size_bytes
        count = math.ceil(data.size / part_size)
        if count > 10_000:
            raise BadRequest("MEDIA_TOO_LARGE", "The file is too large")
        media.upload_id = await storage.create_multipart(media.key, data.mime_type)
        upload = UploadInstructions(
            method="multipart",
            part_size=part_size,
            parts=[
                UploadPart(
                    part_number=n, url=storage.presign_part(media.key, media.upload_id, n, ttl)
                )
                for n in range(1, count + 1)
            ],
            expires_at=expires_at,
        )
    else:
        upload = UploadInstructions(
            method="put",
            url=storage.presign_put(media.key, data.mime_type, ttl),
            headers={"Content-Type": data.mime_type},
            expires_at=expires_at,
        )

    session.add(media)
    await session.commit()
    await session.refresh(media)
    return UploadCreated(media=MediaOut.model_validate(media), upload=upload)


async def _own_media(session: AsyncSession, principal: Principal, media_id: uuid.UUID) -> MediaFile:
    media = await session.get(MediaFile, media_id, with_for_update=True)
    if media is None or media.uploaded_by != principal.id:
        raise _not_found()
    return media


async def _fail(session: AsyncSession, storage: Storage, media: MediaFile, code: str) -> NoReturn:
    media.status = MediaStatus.FAILED
    media.upload_id = None
    await session.commit()
    try:
        await storage.delete(media.key)
    except ClientError:
        logger.warning("could not delete rejected upload", extra={"media_id": str(media.id)})
    raise BadRequest(code, "The uploaded file does not match what was announced")


async def complete_upload(
    session: AsyncSession,
    storage: Storage,
    principal: Principal,
    media_id: uuid.UUID,
    data: UploadComplete,
) -> MediaOut:
    media = await _own_media(session, principal, media_id)
    if media.status == MediaStatus.READY:
        return MediaOut.model_validate(media)  # idempotent retry
    if media.status == MediaStatus.FAILED:
        raise Conflict("UPLOAD_FAILED", "This upload was rejected; start a new one")

    if media.upload_id:
        parts = sorted({(p.part_number, p.etag) for p in data.parts})
        expected = math.ceil(media.size / get_settings().media_part_size_bytes)
        if [n for n, _ in parts] != list(range(1, expected + 1)):
            raise BadRequest("UPLOAD_INCOMPLETE", "Some parts are missing")
        try:
            await storage.complete_multipart(media.key, media.upload_id, parts)
        except ClientError as exc:
            raise BadRequest("UPLOAD_INCOMPLETE", "Storage rejected the parts") from exc
        media.upload_id = None

    info = await storage.head(media.key)
    if info is None:
        raise BadRequest("UPLOAD_INCOMPLETE", "The file has not been uploaded yet")
    if info.size != media.size or info.content_type.lower() != media.mime_type:
        await _fail(session, storage, media, "UPLOAD_MISMATCH")
    if not _looks_like(media.mime_type, await storage.read_head_bytes(media.key)):
        await _fail(session, storage, media, "UPLOAD_MISMATCH")

    media.status = MediaStatus.READY
    queue_video = video.wants_processing(media)
    if queue_video:
        media.video_status = VideoStatus.QUEUED
    record_audit(
        session,
        actor_id=principal.id,
        action="media.upload",
        entity_type="media",
        entity_id=media.id,
        changes={
            "name": media.original_name,
            "mime_type": media.mime_type,
            "size": media.size,
            "purpose": media.purpose,
        },
    )
    await session.commit()
    await session.refresh(media)
    if queue_video:
        await video.enqueue_video(media.id)
    return MediaOut.model_validate(media)


async def abort_upload(
    session: AsyncSession, storage: Storage, principal: Principal, media_id: uuid.UUID
) -> None:
    media = await _own_media(session, principal, media_id)
    if media.status == MediaStatus.READY:
        raise Conflict("MEDIA_READY", "Finished uploads are not cancelled")
    if media.upload_id:
        await storage.abort_multipart(media.key, media.upload_id)
    else:
        await storage.delete(media.key)
    await session.delete(media)
    await session.commit()


async def purge_stale_uploads(session: AsyncSession, storage: Storage) -> int:
    """Delete pending/failed uploads older than MEDIA_PENDING_TTL_HOURS with their objects."""
    cutoff = datetime.now(UTC) - timedelta(hours=get_settings().media_pending_ttl_hours)
    stale = list(
        await session.scalars(
            select(MediaFile)
            .where(MediaFile.status != MediaStatus.READY, MediaFile.created_at < cutoff)
            .limit(500)
        )
    )
    for media in stale:
        try:
            if media.upload_id:
                await storage.abort_multipart(media.key, media.upload_id)
            await storage.delete(media.key)
        except ClientError:
            logger.warning("stale upload cleanup failed", extra={"media_id": str(media.id)})
            continue
        await session.delete(media)
    await session.commit()
    return len(stale)


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------


def _disposition(kind: str, filename: str) -> str:
    ascii_name = "".join(c if c.isascii() and c not in '"\\' else "_" for c in filename)
    return f"{kind}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename, safe='')}"


async def _student_can_see(session: AsyncSession, student_id: uuid.UUID, media: MediaFile) -> bool:
    if media.uploaded_by == student_id:
        return True  # own submission files
    active_groups = _active_group_ids(student_id)
    if media.purpose == MediaPurpose.ASSIGNMENT_ATTACHMENT:
        found = await session.scalar(
            select(Assignment.id)
            .join(AssignmentAttachment, AssignmentAttachment.assignment_id == Assignment.id)
            .where(
                AssignmentAttachment.media_id == media.id, Assignment.group_id.in_(active_groups)
            )
            .limit(1)
        )
        return found is not None
    if media.purpose not in (MediaPurpose.LESSON_VIDEO, MediaPurpose.LESSON_MATERIAL):
        return False
    attached = or_(
        Lesson.video_id == media.id,
        exists().where(LessonMaterial.lesson_id == Lesson.id, LessonMaterial.media_id == media.id),
    )
    released = exists().where(
        LessonRelease.lesson_id == Lesson.id, LessonRelease.group_id.in_(active_groups)
    )
    found = await session.scalar(select(Lesson.id).where(attached, released).limit(1))
    return found is not None


async def _staff_can_see(session: AsyncSession, principal: Principal, media: MediaFile) -> bool:
    if media.uploaded_by == principal.id:
        return True
    if media.purpose in (MediaPurpose.LESSON_VIDEO, MediaPurpose.LESSON_MATERIAL):
        # Courses are shared by every branch, so course.view covers all lesson media.
        return principal.has("course.view")
    if not (principal.has("group.view") or principal.has("submission.grade")):
        return False
    # Assignment files and student work follow the group's data scope.
    stmt = select(Assignment.id).join(Group, Group.id == Assignment.group_id)
    if media.purpose == MediaPurpose.ASSIGNMENT_ATTACHMENT:
        stmt = stmt.join(
            AssignmentAttachment, AssignmentAttachment.assignment_id == Assignment.id
        ).where(AssignmentAttachment.media_id == media.id)
    else:
        stmt = (
            stmt.join(Submission, Submission.assignment_id == Assignment.id)
            .join(SubmissionFile, SubmissionFile.submission_id == Submission.id)
            .where(SubmissionFile.media_id == media.id)
        )
    found = await session.scalar(stmt.where(group_scope_condition(principal)).limit(1))
    return found is not None


async def _visible_media(
    session: AsyncSession, principal: Principal, media_id: uuid.UUID
) -> MediaFile:
    media = await session.get(MediaFile, media_id)
    if media is None or media.status != MediaStatus.READY:
        raise _not_found()
    if principal.user.is_student:
        allowed = await _student_can_see(session, principal.id, media)
    else:
        allowed = await _staff_can_see(session, principal, media)
    if not allowed:
        raise _not_found()
    return media


async def signed_url(
    session: AsyncSession,
    storage: Storage,
    principal: Principal,
    media_id: uuid.UUID,
    download: bool,
) -> SignedUrl:
    media = await _visible_media(session, principal, media_id)
    ttl = get_settings().media_download_url_ttl_seconds
    kind = "attachment" if download else "inline"
    return SignedUrl(
        url=storage.presign_get(
            media.key,
            content_type=media.mime_type,
            disposition=_disposition(kind, media.original_name),
            expires=ttl,
        ),
        expires_at=datetime.now(UTC) + timedelta(seconds=ttl),
    )


# ---------------------------------------------------------------------------
# Video playback (HLS)
# ---------------------------------------------------------------------------

_SEGMENT = re.compile(r"^seg_\d{5}\.ts$")


def _hls_ready(media: MediaFile) -> bool:
    return media.video_status == VideoStatus.DONE and bool(media.hls_renditions)


async def _visible_video(
    session: AsyncSession, principal: Principal, media_id: uuid.UUID
) -> MediaFile:
    media = await _visible_media(session, principal, media_id)
    if media.purpose != MediaPurpose.LESSON_VIDEO:
        raise _not_found()
    return media


async def playback(
    session: AsyncSession, storage: Storage, principal: Principal, media_id: uuid.UUID
) -> Playback:
    media = await _visible_video(session, principal, media_id)
    ttl = get_settings().media_download_url_ttl_seconds
    poster = (
        storage.presign_get(media.thumbnail_key, content_type="image/jpeg", expires=ttl)
        if media.thumbnail_key and _hls_ready(media)
        else None
    )
    return Playback(
        url=storage.presign_get(
            media.key,
            content_type=media.mime_type,
            disposition=_disposition("inline", media.original_name),
            expires=ttl,
        ),
        expires_at=datetime.now(UTC) + timedelta(seconds=ttl),
        # Relative to the API base; the player fetches playlists with its access token.
        hls=f"media/{media.id}/hls/master.m3u8" if _hls_ready(media) else None,
        poster_url=poster,
        duration_seconds=media.duration_seconds,
        video_status=media.video_status,
    )


async def hls_master(session: AsyncSession, principal: Principal, media_id: uuid.UUID) -> str:
    media = await _visible_video(session, principal, media_id)
    if not _hls_ready(media) or media.hls_renditions is None:
        raise _not_found()
    return master_playlist(media.hls_renditions)


async def hls_rendition(
    session: AsyncSession,
    storage: Storage,
    principal: Principal,
    media_id: uuid.UUID,
    name: str,
) -> str:
    """A rendition playlist with every segment replaced by a short-lived signed URL."""
    media = await _visible_video(session, principal, media_id)
    names = {str(r["name"]) for r in media.hls_renditions or []}
    if not _hls_ready(media) or name not in names:
        raise _not_found()
    prefix = f"{video.hls_prefix(media)}{name}/"
    ttl = get_settings().media_download_url_ttl_seconds
    lines = []
    for line in (await storage.read_text(prefix + "index.m3u8")).splitlines():
        entry = line.strip()
        if entry and not entry.startswith("#"):
            if not _SEGMENT.match(entry):
                raise _not_found()  # never sign anything but our own segment names
            line = storage.presign_get(prefix + entry, content_type="video/mp2t", expires=ttl)
        lines.append(line)
    return "\n".join(lines) + "\n"


async def reprocess_video(
    session: AsyncSession, principal: Principal, media_id: uuid.UUID
) -> MediaOut:
    media = await session.get(MediaFile, media_id, with_for_update=True)
    if (
        media is None
        or media.status != MediaStatus.READY
        or media.purpose != MediaPurpose.LESSON_VIDEO
    ):
        raise _not_found()
    if media.video_status in (VideoStatus.QUEUED, VideoStatus.PROCESSING):
        raise Conflict("VIDEO_PROCESSING", "The video is already being processed")
    media.video_status = VideoStatus.QUEUED
    media.video_attempts = 0
    media.video_error = None
    record_audit(
        session,
        actor_id=principal.id,
        action="media.reprocess",
        entity_type="media",
        entity_id=media.id,
        changes={"name": media.original_name},
    )
    await session.commit()
    await session.refresh(media)
    await video.enqueue_video(media.id)
    return MediaOut.model_validate(media)


# ---------------------------------------------------------------------------
# Lesson media
# ---------------------------------------------------------------------------


async def _lesson_media(session: AsyncSession, lesson: Lesson) -> LessonMedia:
    video = await session.get(MediaFile, lesson.video_id) if lesson.video_id else None
    materials = await session.scalars(
        select(MediaFile)
        .join(LessonMaterial, LessonMaterial.media_id == MediaFile.id)
        .where(LessonMaterial.lesson_id == lesson.id, MediaFile.status == MediaStatus.READY)
        .order_by(LessonMaterial.position, LessonMaterial.created_at)
    )
    return LessonMedia(
        video=MediaOut.model_validate(video)
        if video and video.status == MediaStatus.READY
        else None,
        materials=[MediaOut.model_validate(m) for m in materials],
    )


async def _lesson(session: AsyncSession, lesson_id: uuid.UUID, *, lock: bool = False) -> Lesson:
    lesson = await session.get(Lesson, lesson_id, with_for_update=lock)
    if lesson is None:
        raise NotFound("LESSON_NOT_FOUND", "Lesson not found")
    return lesson


async def get_lesson_media(session: AsyncSession, lesson_id: uuid.UUID) -> LessonMedia:
    return await _lesson_media(session, await _lesson(session, lesson_id))


async def my_lesson_media(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID
) -> LessonMedia:
    student = assert_student(principal)
    return await _lesson_media(session, await _visible_lesson(session, student, lesson_id))


async def _ready_media(session: AsyncSession, media_id: uuid.UUID, purpose: str) -> MediaFile:
    media = await session.get(MediaFile, media_id)
    if media is None or media.status != MediaStatus.READY:
        raise _not_found()
    if media.purpose != purpose:
        raise BadRequest("MEDIA_WRONG_PURPOSE", "This file cannot be used here")
    return media


def _audit_lesson_media(
    session: AsyncSession, principal: Principal, lesson: Lesson, change: dict[str, object]
) -> None:
    record_audit(
        session,
        actor_id=principal.id,
        action="lesson.media",
        entity_type="lesson",
        entity_id=lesson.id,
        changes={"lesson": lesson.title, **change},
    )


async def set_video(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID, media_id: uuid.UUID | None
) -> LessonMedia:
    lesson = await _lesson(session, lesson_id, lock=True)
    name = None
    if media_id is not None:
        name = (await _ready_media(session, media_id, MediaPurpose.LESSON_VIDEO)).original_name
    if lesson.video_id != media_id:
        lesson.video_id = media_id
        _audit_lesson_media(session, principal, lesson, {"video": name})
        await session.commit()
    return await _lesson_media(session, lesson)


async def add_material(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID, media_id: uuid.UUID
) -> LessonMedia:
    lesson = await _lesson(session, lesson_id, lock=True)
    media = await _ready_media(session, media_id, MediaPurpose.LESSON_MATERIAL)
    count = (
        await session.scalar(select(func.count()).where(LessonMaterial.lesson_id == lesson.id)) or 0
    )
    if count >= MAX_MATERIALS_PER_LESSON:
        raise BadRequest(
            "TOO_MANY_MATERIALS",
            "Too many materials on this lesson",
            details={"max": MAX_MATERIALS_PER_LESSON},
        )
    session.add(LessonMaterial(lesson_id=lesson.id, media_id=media.id, position=count + 1))
    _audit_lesson_media(session, principal, lesson, {"material_added": media.original_name})
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise Conflict("ALREADY_ATTACHED", "This file is already attached") from exc
    return await _lesson_media(session, lesson)


async def remove_material(
    session: AsyncSession, principal: Principal, lesson_id: uuid.UUID, media_id: uuid.UUID
) -> LessonMedia:
    lesson = await _lesson(session, lesson_id, lock=True)
    link = await session.scalar(
        select(LessonMaterial).where(
            LessonMaterial.lesson_id == lesson.id, LessonMaterial.media_id == media_id
        )
    )
    if link is None:
        raise _not_found()
    media = await session.get(MediaFile, media_id)
    await session.delete(link)
    _audit_lesson_media(
        session, principal, lesson, {"material_removed": media.original_name if media else None}
    )
    await session.commit()
    return await _lesson_media(session, lesson)
