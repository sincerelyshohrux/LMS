"""Phase 3: direct-to-storage uploads, verification, signed downloads and lesson media."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.modules.access.models import UserType
from app.modules.audit.models import AuditLog
from app.modules.media.models import MediaFile
from app.modules.media.service import purge_stale_uploads
from app.modules.media.storage import get_storage
from tests.conftest import Actors, MakeUser, bearer, login

API = "/api/v1"
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 200
PDF = b"%PDF-1.7\n" + b"x" * 300
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100


async def _upload(
    client: AsyncClient,
    token: str,
    data: bytes,
    *,
    name: str = "dars.mp4",
    mime: str = "video/mp4",
    purpose: str = "lesson_video",
    announce_size: int | None = None,
) -> dict[str, Any]:
    """Register an upload, send the bytes to storage like a browser, return the media."""
    created = await client.post(
        f"{API}/media/uploads",
        headers=bearer(token),
        json={
            "filename": name,
            "mime_type": mime,
            "size": announce_size or len(data),
            "purpose": purpose,
        },
    )
    assert created.status_code == 201, created.text
    body: dict[str, Any] = created.json()
    upload = body["upload"]
    async with httpx.AsyncClient() as s3:
        if upload["method"] == "put":
            r = await s3.put(upload["url"], content=data, headers=upload["headers"])
            assert r.status_code == 200, r.text
            body["parts"] = []
        else:
            size = upload["part_size"]
            parts = []
            for part in upload["parts"]:
                start = (part["part_number"] - 1) * size
                r = await s3.put(part["url"], content=data[start : start + size])
                assert r.status_code == 200, r.text
                parts.append({"part_number": part["part_number"], "etag": r.headers["ETag"]})
            body["parts"] = parts
    return body


async def _complete(client: AsyncClient, token: str, body: dict[str, Any]) -> httpx.Response:
    return await client.post(
        f"{API}/media/{body['media']['id']}/complete",
        headers=bearer(token),
        json={"parts": body["parts"]},
    )


async def _lesson(client: AsyncClient, token: str) -> tuple[str, str]:
    course = await client.post(f"{API}/courses", headers=bearer(token), json={"title": "Media"})
    detail = await client.post(
        f"{API}/courses/{course.json()['id']}/modules", headers=bearer(token), json={"title": "M"}
    )
    module_id = detail.json()["modules"][0]["id"]
    lesson = await client.post(
        f"{API}/modules/{module_id}/lessons", headers=bearer(token), json={"title": "Dars 1"}
    )
    return course.json()["id"], lesson.json()["id"]


async def test_put_upload_verify_attach_and_play(client: AsyncClient, actors: Actors) -> None:
    body = await _upload(client, actors.teacher, MP4)
    assert body["media"]["status"] == "pending"
    assert body["upload"]["method"] == "put"

    done = await _complete(client, actors.teacher, body)
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "ready"
    again = await _complete(client, actors.teacher, body)  # idempotent retry
    assert again.status_code == 200

    async with get_sessionmaker()() as session:
        audit = await session.scalar(select(AuditLog).where(AuditLog.action == "media.upload"))
        assert audit is not None and audit.changes["size"] == len(MP4)

    _, lesson_id = await _lesson(client, actors.admin)
    media_id = body["media"]["id"]
    attached = await client.put(
        f"{API}/lessons/{lesson_id}/video",
        headers=bearer(actors.teacher),
        json={"media_id": media_id},
    )
    assert attached.status_code == 200, attached.text
    assert attached.json()["video"]["id"] == media_id
    # A video cannot be attached as a material.
    wrong = await client.post(
        f"{API}/lessons/{lesson_id}/materials",
        headers=bearer(actors.teacher),
        json={"media_id": media_id},
    )
    assert wrong.json()["error"]["code"] == "MEDIA_WRONG_PURPOSE"

    signed = await client.get(f"{API}/media/{media_id}/url", headers=bearer(actors.admin))
    assert signed.status_code == 200
    async with httpx.AsyncClient() as s3:
        got = await s3.get(signed.json()["url"])
    assert got.content == MP4
    assert got.headers["content-disposition"].startswith("inline;")
    assert got.headers["content-type"] == "video/mp4"

    cleared = await client.put(
        f"{API}/lessons/{lesson_id}/video", headers=bearer(actors.teacher), json={"media_id": None}
    )
    assert cleared.json()["video"] is None


async def test_upload_rules_and_verification(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    def ask(**overrides: Any) -> dict[str, Any]:
        return {
            "filename": "a.pdf",
            "mime_type": "application/pdf",
            "size": 10,
            "purpose": "lesson_material",
        } | overrides

    url = f"{API}/media/uploads"
    exe = await client.post(
        url, headers=bearer(actors.teacher), json=ask(mime_type="application/x-msdownload")
    )
    assert exe.json()["error"]["code"] == "MEDIA_TYPE_NOT_ALLOWED"
    video_as_material = await client.post(
        url, headers=bearer(actors.teacher), json=ask(mime_type="video/mp4")
    )
    assert video_as_material.json()["error"]["code"] == "MEDIA_TYPE_NOT_ALLOWED"
    big = await client.post(url, headers=bearer(actors.teacher), json=ask(size=51 * 1024**2))
    assert big.json()["error"]["code"] == "MEDIA_TOO_LARGE"

    await make_user("ali", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    student = await login(client, "ali")
    assert (await client.post(url, headers=bearer(student), json=ask())).status_code == 403

    # Nothing uploaded yet: stays pending so the browser can retry.
    pending = await client.post(url, headers=bearer(actors.teacher), json=ask())
    media_id = pending.json()["media"]["id"]
    early = await client.post(
        f"{API}/media/{media_id}/complete", headers=bearer(actors.teacher), json={}
    )
    assert early.json()["error"]["code"] == "UPLOAD_INCOMPLETE"
    # Only the uploader may complete or cancel it.
    other = await client.post(
        f"{API}/media/{media_id}/complete", headers=bearer(actors.admin), json={}
    )
    assert other.status_code == 404
    cancel = await client.delete(f"{API}/media/{media_id}", headers=bearer(actors.teacher))
    assert cancel.status_code == 204

    # A PNG announced as a PDF is rejected after the upload and removed from storage.
    fake = await _upload(
        client, actors.teacher, PNG, name="x.pdf", mime="application/pdf", purpose="lesson_material"
    )
    rejected = await _complete(client, actors.teacher, fake)
    assert rejected.json()["error"]["code"] == "UPLOAD_MISMATCH"
    async with get_sessionmaker()() as session:
        row = await session.get(MediaFile, uuid.UUID(fake["media"]["id"]))
        assert row is not None and row.status == "failed"
        assert await get_storage().head(row.key) is None

    # Fewer bytes than announced: also rejected.
    short = await _upload(
        client,
        actors.teacher,
        PDF,
        name="b.pdf",
        mime="application/pdf",
        purpose="lesson_material",
        announce_size=len(PDF) + 1,
    )
    assert (await _complete(client, actors.teacher, short)).json()["error"]["code"] in {
        "UPLOAD_MISMATCH",
        "UPLOAD_INCOMPLETE",
    }


async def test_multipart_upload(
    client: AsyncClient, actors: Actors, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "media_multipart_threshold_bytes", 1024)
    monkeypatch.setattr(settings, "media_part_size_bytes", 5 * 1024 * 1024)
    data = MP4 + b"\x01" * (5 * 1024 * 1024)

    body = await _upload(client, actors.teacher, data, name="katta.mp4")
    assert body["upload"]["method"] == "multipart"
    assert len(body["upload"]["parts"]) == 2

    missing = await client.post(
        f"{API}/media/{body['media']['id']}/complete",
        headers=bearer(actors.teacher),
        json={"parts": body["parts"][:1]},
    )
    assert missing.json()["error"]["code"] == "UPLOAD_INCOMPLETE"
    done = await _complete(client, actors.teacher, body)
    assert done.status_code == 200, done.text
    assert done.json()["size"] == len(data)


async def test_student_access_follows_release_and_membership(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    course_id, lesson_id = await _lesson(client, actors.admin)
    material = await _upload(
        client,
        actors.teacher,
        PDF,
        name="Qo'llanma №1.pdf",
        mime="application/pdf",
        purpose="lesson_material",
    )
    assert (await _complete(client, actors.teacher, material)).status_code == 200
    media_id = material["media"]["id"]
    added = await client.post(
        f"{API}/lessons/{lesson_id}/materials",
        headers=bearer(actors.teacher),
        json={"media_id": media_id},
    )
    assert [m["id"] for m in added.json()["materials"]] == [media_id]
    duplicate = await client.post(
        f"{API}/lessons/{lesson_id}/materials",
        headers=bearer(actors.teacher),
        json={"media_id": media_id},
    )
    assert duplicate.json()["error"]["code"] == "ALREADY_ATTACHED"

    group = await client.post(
        f"{API}/groups",
        headers=bearer(actors.admin),
        json={
            "name": "M-1",
            "course_id": course_id,
            "teacher_id": str(actors.teacher_user.id),
            "start_date": "2026-11-02",
        },
    )
    group_id = group.json()["id"]
    student = await make_user("ali", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    member = await client.post(
        f"{API}/groups/{group_id}/students",
        headers=bearer(actors.admin),
        json={"student_id": str(student.id)},
    )
    token = await login(client, "ali")
    url = f"{API}/media/{media_id}/url?download=true"

    # Not released yet: the file does not exist for the student.
    assert (await client.get(url, headers=bearer(token))).status_code == 404
    assert (
        await client.get(f"{API}/me/lessons/{lesson_id}/media", headers=bearer(token))
    ).status_code == 404

    await client.post(
        f"{API}/groups/{group_id}/releases",
        headers=bearer(actors.teacher),
        json={"lesson_id": lesson_id},
    )
    mine = await client.get(f"{API}/me/lessons/{lesson_id}/media", headers=bearer(token))
    assert [m["id"] for m in mine.json()["materials"]] == [media_id]
    signed = await client.get(url, headers=bearer(token))
    assert signed.status_code == 200
    async with httpx.AsyncClient() as s3:
        got = await s3.get(signed.json()["url"])
    assert got.content == PDF
    assert got.headers["content-disposition"].startswith("attachment;")
    assert "filename*=UTF-8''Qo%27llanma%20%E2%84%961.pdf" in got.headers["content-disposition"]
    expires = datetime.fromisoformat(signed.json()["expires_at"])
    assert expires - datetime.now(UTC) <= timedelta(hours=2)

    # Frozen membership closes access again.
    await client.patch(
        f"{API}/groups/{group_id}/students/{member.json()['id']}",
        headers=bearer(actors.admin),
        json={"status": "frozen"},
    )
    assert (await client.get(url, headers=bearer(token))).status_code == 404


async def test_purge_removes_stale_pending_uploads(client: AsyncClient, actors: Actors) -> None:
    stale = await _upload(client, actors.teacher, MP4)
    fresh = await client.post(
        f"{API}/media/uploads",
        headers=bearer(actors.teacher),
        json={"filename": "b.mp4", "mime_type": "video/mp4", "size": 10, "purpose": "lesson_video"},
    )
    async with get_sessionmaker()() as session:
        await session.execute(
            update(MediaFile)
            .where(MediaFile.id == uuid.UUID(stale["media"]["id"]))
            .values(created_at=datetime.now(UTC) - timedelta(hours=25))
        )
        await session.commit()
        key = (await session.get(MediaFile, uuid.UUID(stale["media"]["id"]))).key  # type: ignore[union-attr]
        assert await purge_stale_uploads(session, get_storage()) == 1

    async with get_sessionmaker()() as session:
        assert await session.get(MediaFile, uuid.UUID(stale["media"]["id"])) is None
        assert await session.get(MediaFile, uuid.UUID(fresh.json()["media"]["id"])) is not None
    assert await get_storage().head(key) is None
