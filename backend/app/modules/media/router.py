import uuid

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import get_principal
from app.core.permissions import Principal, require_permission
from app.modules.media import service
from app.modules.media.schemas import (
    LessonMaterialIn,
    LessonMedia,
    LessonVideoIn,
    MediaOut,
    Playback,
    SignedUrl,
    UploadComplete,
    UploadCreate,
    UploadCreated,
)
from app.modules.media.storage import Storage, get_storage

media_router = APIRouter(tags=["media"])


@media_router.post(
    "/media/uploads", response_model=UploadCreated, status_code=status.HTTP_201_CREATED
)
async def create_upload(
    data: UploadCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
) -> UploadCreated:
    return await service.create_upload(session, storage, principal, data)


@media_router.post("/media/{media_id}/complete", response_model=MediaOut)
async def complete_upload(
    media_id: uuid.UUID,
    data: UploadComplete,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
) -> MediaOut:
    return await service.complete_upload(session, storage, principal, media_id, data)


@media_router.delete("/media/{media_id}", status_code=status.HTTP_204_NO_CONTENT)
async def abort_upload(
    media_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
) -> None:
    await service.abort_upload(session, storage, principal, media_id)


@media_router.get("/media/{media_id}/url", response_model=SignedUrl)
async def media_url(
    media_id: uuid.UUID,
    download: bool = Query(False, description="Ask the browser to save instead of display"),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
) -> SignedUrl:
    return await service.signed_url(session, storage, principal, media_id, download)


# Playlists carry signed URLs; the API middleware already marks responses no-store.
HLS_TYPE = "application/vnd.apple.mpegurl"


@media_router.get("/media/{media_id}/playback", response_model=Playback)
async def media_playback(
    media_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
) -> Playback:
    return await service.playback(session, storage, principal, media_id)


@media_router.get("/media/{media_id}/hls/master.m3u8", response_class=Response)
async def hls_master(
    media_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> Response:
    body = await service.hls_master(session, principal, media_id)
    return Response(body, media_type=HLS_TYPE)


@media_router.get("/media/{media_id}/hls/{name}/index.m3u8", response_class=Response)
async def hls_rendition(
    media_id: uuid.UUID,
    name: str = Path(pattern=r"^\d{2,4}p$"),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
    storage: Storage = Depends(get_storage),
) -> Response:
    body = await service.hls_rendition(session, storage, principal, media_id, name)
    return Response(body, media_type=HLS_TYPE)


@media_router.post("/media/{media_id}/reprocess", response_model=MediaOut)
async def reprocess_video(
    media_id: uuid.UUID,
    principal: Principal = Depends(require_permission("lesson.manage")),
    session: AsyncSession = Depends(get_session),
) -> MediaOut:
    return await service.reprocess_video(session, principal, media_id)


@media_router.get("/lessons/{lesson_id}/media", response_model=LessonMedia)
async def lesson_media(
    lesson_id: uuid.UUID,
    _: Principal = Depends(require_permission("course.view")),
    session: AsyncSession = Depends(get_session),
) -> LessonMedia:
    return await service.get_lesson_media(session, lesson_id)


@media_router.put("/lessons/{lesson_id}/video", response_model=LessonMedia)
async def set_lesson_video(
    lesson_id: uuid.UUID,
    data: LessonVideoIn,
    principal: Principal = Depends(require_permission("lesson.manage")),
    session: AsyncSession = Depends(get_session),
) -> LessonMedia:
    return await service.set_video(session, principal, lesson_id, data.media_id)


@media_router.post("/lessons/{lesson_id}/materials", response_model=LessonMedia)
async def add_lesson_material(
    lesson_id: uuid.UUID,
    data: LessonMaterialIn,
    principal: Principal = Depends(require_permission("lesson.manage")),
    session: AsyncSession = Depends(get_session),
) -> LessonMedia:
    return await service.add_material(session, principal, lesson_id, data.media_id)


@media_router.delete("/lessons/{lesson_id}/materials/{media_id}", response_model=LessonMedia)
async def remove_lesson_material(
    lesson_id: uuid.UUID,
    media_id: uuid.UUID,
    principal: Principal = Depends(require_permission("lesson.manage")),
    session: AsyncSession = Depends(get_session),
) -> LessonMedia:
    return await service.remove_material(session, principal, lesson_id, media_id)


@media_router.get("/me/lessons/{lesson_id}/media", response_model=LessonMedia, tags=["cabinet"])
async def my_lesson_media(
    lesson_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> LessonMedia:
    return await service.my_lesson_media(session, principal, lesson_id)
