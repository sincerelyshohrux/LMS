"""Phase 9: HLS processing of lesson videos, posters, signed playlists and retries.

ffmpeg itself is replaced by fakes that write small files, so the tests cover the job's
state machine, storage layout, access checks and playlist signing without a real encode.
"""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import update

from app.core.db import get_sessionmaker
from app.modules.access.models import UserType
from app.modules.media import transcode
from app.modules.media.models import MediaFile
from app.modules.media.storage import get_storage
from app.modules.media.transcode import Probe, Rendition, TranscodeError, plan_renditions
from app.modules.media.video import process_video, sweep_videos
from tests.conftest import Actors, MakeUser, bearer, login
from tests.test_media import MP4, _complete, _lesson, _upload

API = "/api/v1"
SEGMENT = b"\x47" + b"\x00" * 187  # one MPEG-TS packet


def test_rendition_ladder() -> None:
    names = [r.name for r in plan_renditions(Probe(60, 1920, 1080))]
    assert names == ["360p", "720p", "1080p"]
    hd = plan_renditions(Probe(60, 1280, 720))
    assert [(r.width, r.height) for r in hd] == [(640, 360), (1280, 720)]
    tiny = plan_renditions(Probe(5, 320, 240))
    assert [(r.name, r.width, r.height) for r in tiny] == [("240p", 320, 240)]
    portrait = plan_renditions(Probe(30, 1080, 1920))
    assert (portrait[0].width, portrait[0].height) == (202, 360)
    master = transcode.master_playlist(
        [{"name": "360p", "width": 640, "height": 360, "bandwidth": 952_000}]
    )
    assert master.splitlines() == [
        "#EXTM3U",
        "#EXT-X-VERSION:3",
        "#EXT-X-STREAM-INF:BANDWIDTH=952000,RESOLUTION=640x360",
        "360p/index.m3u8",
    ]


def _fake_ffmpeg(monkeypatch: pytest.MonkeyPatch, *, fail: bool = False) -> None:
    async def probe(_: Path) -> Probe:
        return Probe(duration=12.5, width=1280, height=720)

    async def encode(_: Path, out_dir: Path, rendition: Rendition) -> None:
        if fail:
            raise TranscodeError("ffmpeg failed: Invalid data found when processing input")
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "seg_00000.ts").write_bytes(SEGMENT)
        (out_dir / "seg_00001.ts").write_bytes(SEGMENT)
        (out_dir / "index.m3u8").write_text(
            "#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:6\n#EXT-X-PLAYLIST-TYPE:VOD\n"
            "#EXTINF:6.0,\nseg_00000.ts\n#EXTINF:6.5,\nseg_00001.ts\n#EXT-X-ENDLIST\n"
        )

    async def poster(_: Path, target: Path, __: float) -> None:
        target.write_bytes(b"\xff\xd8\xff\xe0fake-jpeg")

    monkeypatch.setattr(transcode, "probe", probe)
    monkeypatch.setattr(transcode, "encode", encode)
    monkeypatch.setattr(transcode, "poster", poster)


async def _video(client: AsyncClient, actors: Actors) -> tuple[str, str, str]:
    body = await _upload(client, actors.teacher, MP4)
    done = await _complete(client, actors.teacher, body)
    assert done.status_code == 200, done.text
    assert done.json()["video_status"] == "queued"
    course_id, lesson_id = await _lesson(client, actors.admin)
    media_id = body["media"]["id"]
    await client.put(
        f"{API}/lessons/{lesson_id}/video",
        headers=bearer(actors.teacher),
        json={"media_id": media_id},
    )
    return media_id, lesson_id, course_id


async def test_process_and_play_hls(
    client: AsyncClient,
    actors: Actors,
    make_user: MakeUser,
    branch: uuid.UUID,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    media_id, lesson_id, _ = await _video(client, actors)
    teacher = bearer(actors.teacher)

    # Before processing the original plays and there is no HLS yet.
    before = (await client.get(f"{API}/media/{media_id}/playback", headers=teacher)).json()
    assert before["hls"] is None and before["video_status"] == "queued"
    assert (
        await client.get(f"{API}/media/{media_id}/hls/master.m3u8", headers=teacher)
    ).status_code == 404

    _fake_ffmpeg(monkeypatch)
    storage = get_storage()
    assert await process_video(uuid.UUID(media_id), storage) == "done"
    assert await process_video(uuid.UUID(media_id), storage) == "skipped"  # not queued

    lesson = (await client.get(f"{API}/lessons/{lesson_id}/media", headers=teacher)).json()
    assert lesson["video"]["video_status"] == "done"
    assert lesson["video"]["duration_seconds"] == 12.5

    play = (await client.get(f"{API}/media/{media_id}/playback", headers=teacher)).json()
    assert play["hls"] == f"media/{media_id}/hls/master.m3u8"
    async with httpx.AsyncClient() as s3:
        assert (await s3.get(play["poster_url"])).content.startswith(b"\xff\xd8\xff")

    master = await client.get(f"{API}/{play['hls']}", headers=teacher)
    assert master.status_code == 200
    assert master.headers["content-type"].startswith("application/vnd.apple.mpegurl")
    assert "no-store" in master.headers["cache-control"]
    assert "360p/index.m3u8" in master.text and "720p/index.m3u8" in master.text

    rendition = await client.get(f"{API}/media/{media_id}/hls/720p/index.m3u8", headers=teacher)
    urls = [line for line in rendition.text.splitlines() if not line.startswith("#")]
    assert len(urls) == 2 and all("X-Amz-Signature" in u for u in urls)
    async with httpx.AsyncClient() as s3:
        segment = await s3.get(urls[0])
    assert segment.content == SEGMENT
    assert segment.headers["content-type"] == "video/mp2t"

    # Unknown or malformed rendition names.
    missing = await client.get(f"{API}/media/{media_id}/hls/1080p/index.m3u8", headers=teacher)
    assert missing.status_code == 404
    bad = await client.get(f"{API}/media/{media_id}/hls/..%2Fx/index.m3u8", headers=teacher)
    assert bad.status_code in (404, 422)

    # A student outside any group with this lesson sees nothing.
    await make_user("ali", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    student = bearer(await login(client, "ali"))
    assert (
        await client.get(f"{API}/media/{media_id}/playback", headers=student)
    ).status_code == 404
    assert (
        await client.get(f"{API}/media/{media_id}/hls/master.m3u8", headers=student)
    ).status_code == 404


async def test_failures_retry_and_reprocess(
    client: AsyncClient, actors: Actors, monkeypatch: pytest.MonkeyPatch
) -> None:
    media_id, _, _ = await _video(client, actors)
    mid = uuid.UUID(media_id)
    storage = get_storage()
    _fake_ffmpeg(monkeypatch, fail=True)

    assert await process_video(mid, storage) == "retry"
    async with get_sessionmaker()() as session:
        media = await session.get(MediaFile, mid)
        assert media is not None
        assert media.video_status == "queued" and media.video_attempts == 1
        assert media.video_error is not None and "Invalid data" in media.video_error
        # Two more failures use up the attempts.
        await session.execute(update(MediaFile).where(MediaFile.id == mid).values(video_attempts=2))
        await session.commit()
    assert await process_video(mid, storage) == "failed"

    teacher = bearer(actors.teacher)
    play = (await client.get(f"{API}/media/{media_id}/playback", headers=teacher)).json()
    assert play["video_status"] == "failed" and play["hls"] is None and play["url"]

    # Reprocessing (lesson.manage) starts over; it is refused while a job is pending.
    again = await client.post(f"{API}/media/{media_id}/reprocess", headers=teacher)
    assert again.status_code == 200, again.text
    assert again.json()["video_status"] == "queued"
    busy = await client.post(f"{API}/media/{media_id}/reprocess", headers=teacher)
    assert busy.json()["error"]["code"] == "VIDEO_PROCESSING"

    _fake_ffmpeg(monkeypatch)
    assert await process_video(mid, storage) == "done"


async def test_sweeper_rescues_stalled_jobs(client: AsyncClient, actors: Actors) -> None:
    media_id, _, _ = await _video(client, actors)
    mid = uuid.UUID(media_id)
    long_ago = datetime.now(UTC) - timedelta(days=1)
    async with get_sessionmaker()() as session:
        await session.execute(
            update(MediaFile)
            .where(MediaFile.id == mid)
            .values(video_status="processing", video_attempts=1, video_started_at=long_ago)
        )
        await session.commit()
        await sweep_videos(session)
        media = await session.get(MediaFile, mid)
        assert media is not None
        await session.refresh(media)
        assert media.video_status == "queued"
        assert media.video_error == "Processing was interrupted"
        # Old queued work is enqueued again.
        await session.execute(
            update(MediaFile).where(MediaFile.id == mid).values(updated_at=long_ago)
        )
        await session.commit()
        assert await sweep_videos(session) == 1
