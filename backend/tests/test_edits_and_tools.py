"""Editing paths the feature tests do not reach: course structure, people, leads, ffmpeg runs."""

import json
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.modules.access.models import UserType
from app.modules.media import transcode
from app.modules.media.transcode import TranscodeError
from tests.conftest import Actors, MakeUser, bearer
from tests.test_academics import _course_with_lessons

API = "/api/v1"


# --- Courses: modules and lessons ------------------------------------------------------


async def test_course_structure_edits(client: AsyncClient, actors: Actors) -> None:
    h = bearer(actors.admin)
    course = await _course_with_lessons(client, actors.admin, lessons=3)
    cid = course["id"]
    module = course["modules"][0]
    lessons = [lesson["id"] for lesson in module["lessons"]]

    r = await client.patch(
        f"{API}/courses/{cid}", headers=h, json={"title": "Python Pro", "duration_months": 8}
    )
    assert r.status_code == 200 and r.json()["title"] == "Python Pro"
    found = await client.get(f"{API}/courses", headers=h, params={"search": "pro"})
    assert [c["id"] for c in found.json()["items"]] == [cid]
    assert (await client.get(f"{API}/courses", headers=h, params={"search": "zzz"})).json()[
        "total"
    ] == 0

    second = await client.post(f"{API}/courses/{cid}/modules", headers=h, json={"title": "B"})
    m2 = second.json()["modules"][1]["id"]
    renamed = await client.patch(f"{API}/modules/{m2}", headers=h, json={"title": "Ilg'or"})
    assert renamed.json()["modules"][1]["title"] == "Ilg'or"
    order = await client.put(
        f"{API}/courses/{cid}/modules/order", headers=h, json={"ids": [m2, module["id"]]}
    )
    assert [m["id"] for m in order.json()["modules"]] == [m2, module["id"]]
    partial = await client.put(f"{API}/courses/{cid}/modules/order", headers=h, json={"ids": [m2]})
    assert partial.status_code == 400

    lesson = await client.patch(
        f"{API}/lessons/{lessons[0]}", headers=h, json={"title": "Kirish", "content": "# Yangi"}
    )
    assert lesson.json()["title"] == "Kirish" and lesson.json()["content"] == "# Yangi"
    reordered = await client.put(
        f"{API}/modules/{module['id']}/lessons/order", headers=h, json={"ids": lessons[::-1]}
    )
    mod = next(m for m in reordered.json()["modules"] if m["id"] == module["id"])
    assert [x["id"] for x in mod["lessons"]] == lessons[::-1]

    assert (await client.delete(f"{API}/lessons/{lessons[1]}", headers=h)).status_code == 204
    assert (await client.get(f"{API}/lessons/{lessons[1]}", headers=h)).status_code == 404
    after = await client.delete(f"{API}/modules/{m2}", headers=h)
    assert [m["id"] for m in after.json()["modules"]] == [module["id"]]

    # Teachers read courses but do not edit them.
    t = await client.patch(f"{API}/courses/{cid}", headers=bearer(actors.teacher), json={})
    assert t.status_code == 403


# --- People ------------------------------------------------------------------------------


async def test_staff_and_student_updates(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    h = bearer(actors.admin)
    student = await make_user("ali", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    teacher = await make_user("ustoz", role="Teacher", user_type=UserType.STAFF, branch_id=branch)

    r = await client.patch(
        f"{API}/students/{student.id}",
        headers=h,
        json={"full_name": "Ali Valiyev", "phone": "+998 90 111 22 33", "email": "ali@example.com"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["phone"] == "+998901112233" and r.json()["full_name"] == "Ali Valiyev"
    both_gone = await client.patch(
        f"{API}/students/{student.id}", headers=h, json={"phone": None, "username": None}
    )
    assert both_gone.json()["error"]["code"] == "LOGIN_IDENTIFIER_REQUIRED"
    taken = await client.patch(
        f"{API}/students/{student.id}", headers=h, json={"username": "ustoz"}
    )
    assert taken.status_code == 409
    listed = await client.get(f"{API}/students", headers=h, params={"search": "valiyev"})
    assert [s["id"] for s in listed.json()["items"]] == [str(student.id)]
    inactive = await client.get(f"{API}/students", headers=h, params={"is_active": "false"})
    assert inactive.json()["total"] == 0

    renamed = await client.patch(
        f"{API}/staff/{teacher.id}", headers=h, json={"full_name": "Ustoz Karimov"}
    )
    assert renamed.status_code == 200 and renamed.json()["full_name"] == "Ustoz Karimov"
    unknown_branch = await client.patch(
        f"{API}/staff/{teacher.id}", headers=h, json={"branch_id": str(uuid.uuid4())}
    )
    assert unknown_branch.status_code in (400, 404)
    # Nobody edits their own account through the staff endpoint.
    me = await client.patch(
        f"{API}/staff/{actors.admin_user.id}", headers=h, json={"full_name": "Men"}
    )
    assert me.status_code == 403


# --- Leads -------------------------------------------------------------------------------


async def test_lead_filters_and_updates(client: AsyncClient, actors: Actors) -> None:
    h = bearer(actors.admin)
    course = await _course_with_lessons(client, actors.admin, lessons=1)
    a = await client.post(
        f"{API}/leads",
        headers=h,
        json={"full_name": "Madina", "phone": "+998901110000", "source": "instagram"},
    )
    b = await client.post(
        f"{API}/leads",
        headers=h,
        json={"full_name": "Sardor", "phone": "+998902220000", "course_id": course["id"]},
    )
    assert a.status_code == 201 and b.status_code == 201

    async def names(**params: str) -> list[str]:
        r = await client.get(f"{API}/leads", headers=h, params=params)
        return sorted(x["full_name"] for x in r.json()["items"])

    assert await names(search="madi") == ["Madina"]
    assert await names(search="2220") == ["Sardor"]  # by phone digits
    assert await names(course_id=course["id"]) == ["Sardor"]
    assert await names(mine="true") == []
    assert await names(status="new") == ["Madina", "Sardor"]

    lid = a.json()["id"]
    r = await client.patch(
        f"{API}/leads/{lid}",
        headers=h,
        json={
            "full_name": "Madina Karimova",
            "course_id": course["id"],
            "assigned_to": str(actors.admin_user.id),
            "note": "Kechqurun qo'ng'iroq qilish",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["full_name"] == "Madina Karimova" and r.json()["course"]["id"] == course["id"]
    assert await names(mine="true") == ["Madina Karimova"]
    cleared = await client.patch(
        f"{API}/leads/{lid}", headers=h, json={"clear_course": True, "clear_assigned": True}
    )
    assert cleared.json()["course"] is None and cleared.json()["assigned_to"] is None

    for body, code in (
        ({"course_id": str(uuid.uuid4())}, "COURSE_NOT_FOUND"),
        ({"assigned_to": str(uuid.uuid4())}, "ASSIGNEE_INVALID"),
        ({"trial_group_id": str(uuid.uuid4())}, "GROUP_NOT_FOUND"),
    ):
        bad = await client.patch(f"{API}/leads/{lid}", headers=h, json=body)
        assert bad.json()["error"]["code"] == code, bad.text


# --- ffmpeg / ffprobe runs ---------------------------------------------------------------


def _fake_tool(tmp_path: Path, name: str, script: str) -> str:
    path = tmp_path / name
    path.write_text("#!/bin/sh\n" + script)
    path.chmod(0o755)
    return str(path)


@pytest.fixture
def tools(tmp_path: Path) -> Iterator[Path]:
    """A folder for fake ffmpeg/ffprobe scripts; settings are re-read after the test."""
    yield tmp_path
    get_settings.cache_clear()


async def test_probe_reads_size_and_rotation(tools: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    out = {
        "streams": [{"width": 1920, "height": 1080, "side_data_list": [{"rotation": -90}]}],
        "format": {"duration": "12.5"},
    }
    monkeypatch.setenv(
        "MEDIA_FFPROBE_PATH", _fake_tool(tools, "ffprobe", f"echo '{json.dumps(out)}'\n")
    )
    get_settings.cache_clear()
    probe = await transcode.probe(tools / "in.mp4")
    # A phone video stored landscape with a rotation plays as portrait.
    assert (probe.width, probe.height, probe.duration) == (1080, 1920, 12.5)


async def test_probe_rejects_files_without_video(
    tools: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(
        "MEDIA_FFPROBE_PATH", _fake_tool(tools, "ffprobe", "echo '{\"streams\": []}'\n")
    )
    get_settings.cache_clear()
    with pytest.raises(TranscodeError, match="No video stream"):
        await transcode.probe(tools / "in.mp4")


async def test_tool_failure_and_timeout(tools: Path) -> None:
    failing = _fake_tool(tools, "ffmpeg", "echo 'bad input' >&2\nexit 1\n")
    with pytest.raises(TranscodeError, match="ffmpeg failed: bad input"):
        await transcode._run([failing], limit=10)
    slow = _fake_tool(tools, "slow", "sleep 5\n")
    with pytest.raises(TranscodeError, match="slow timed out"):
        await transcode._run([slow], limit=0.2)


async def test_encode_and_poster_call_ffmpeg(tools: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log = tools / "args.txt"
    monkeypatch.setenv("MEDIA_FFMPEG_PATH", _fake_tool(tools, "ffmpeg", f'echo "$@" >> {log}\n'))
    get_settings.cache_clear()
    rendition = transcode.plan_renditions(transcode.Probe(duration=60, width=1280, height=720))[0]
    await transcode.encode(tools / "in.mp4", tools / "out" / rendition.name, rendition)
    await transcode.poster(tools / "in.mp4", tools / "poster.jpg", duration=60)
    calls = log.read_text().splitlines()
    assert len(calls) == 2
    assert "-hls_playlist_type vod" in calls[0] and str(tools / "out") in calls[0]
    assert "poster.jpg" in calls[1]
    assert (tools / "out" / rendition.name).is_dir()
