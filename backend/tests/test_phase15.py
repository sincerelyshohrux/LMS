"""Phase 15: student progress, the leads CRM and course certificates."""

import uuid

from httpx import AsyncClient

from app.modules.access.models import UserType
from tests.conftest import Actors, MakeUser, bearer, login
from tests.test_assignments import _assignment, _submit
from tests.test_assignments import _setup as assignments_setup
from tests.test_media import PNG, _complete, _upload
from tests.test_phase14 import _mark

API = "/api/v1"


async def test_student_progress(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s = await assignments_setup(client, actors, make_user, branch)
    await _mark(client, actors, s.group_id, s.student_id, "present")
    a = await _assignment(client, actors.teacher, s.group_id, max_score=10)
    sub = (await _submit(client, s.student, a["id"], text="Javob")).json()["submissions"][0]
    await client.post(
        f"{API}/submissions/{sub['id']}/grade", headers=bearer(actors.teacher), json={"score": 8}
    )

    r = await client.get(f"{API}/students/{s.student_id}/progress", headers=bearer(actors.teacher))
    assert r.status_code == 200, r.text
    body = r.json()
    group = body["groups"][0]
    assert group["attendance"]["percent"] == 100
    assert group["homework"] == {"due": 1, "done": 1, "graded": 1, "average_percent": 80.0}
    assert len(body["months"]) == 6
    assert body["months"][-1]["homework"] == 80.0

    mine = await client.get(f"{API}/me/progress?months=3", headers=bearer(s.student))
    assert mine.status_code == 200
    assert len(mine.json()["months"]) == 3
    # A student cannot read someone else's progress through the staff route.
    other = await client.get(f"{API}/students/{s.student_id}/progress", headers=bearer(s.student))
    assert other.status_code == 403


async def test_leads_flow(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s = await assignments_setup(client, actors, make_user, branch)
    lead = await client.post(
        f"{API}/leads",
        headers=bearer(actors.admin),
        json={"full_name": "Vali Karimov", "phone": "+998 90 123 45 67", "source": "instagram"},
    )
    assert lead.status_code == 201, lead.text
    lid = lead.json()["id"]
    assert lead.json()["status"] == "new"
    dup = await client.post(
        f"{API}/leads",
        headers=bearer(actors.admin),
        json={"full_name": "Vali", "phone": "+998901234567"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "LEAD_DUPLICATE"

    # Teachers do not see leads.
    assert (await client.get(f"{API}/leads", headers=bearer(actors.teacher))).status_code == 403

    lost = await client.post(
        f"{API}/leads/{lid}/status", headers=bearer(actors.admin), json={"status": "lost"}
    )
    assert lost.status_code == 422  # a reason is required
    r = await client.post(
        f"{API}/leads/{lid}/status", headers=bearer(actors.admin), json={"status": "contacted"}
    )
    assert r.json()["status"] == "contacted"
    r = await client.post(
        f"{API}/leads/{lid}/notes",
        headers=bearer(actors.admin),
        json={"text": "Qo'ng'iroq qilindi"},
    )
    assert [e["kind"] for e in r.json()["events"]] == ["note", "status", "created"]

    found = await client.get(f"{API}/leads?search=123 45", headers=bearer(actors.admin))
    assert found.json()["total"] == 1

    conv = await client.post(
        f"{API}/leads/{lid}/convert",
        headers=bearer(actors.admin),
        json={"username": "vali", "group_id": s.group_id},
    )
    assert conv.status_code == 200, conv.text
    data = conv.json()
    assert data["lead"]["status"] == "enrolled"
    assert data["group_error"] is None
    password = data["created"]["generated_password"]
    assert password
    student = await login(client, "vali", password)
    assert student
    members = await client.get(f"{API}/groups/{s.group_id}/students", headers=bearer(actors.admin))
    assert "Vali Karimov" in members.text

    again = await client.post(f"{API}/leads/{lid}/convert", headers=bearer(actors.admin), json={})
    assert again.status_code == 409
    # The password never shows up again.
    detail = await client.get(f"{API}/leads/{lid}", headers=bearer(actors.admin))
    assert password not in detail.text

    board = (await client.get(f"{API}/leads/board", headers=bearer(actors.admin))).json()
    assert board["counts"]["enrolled"] == 1
    assert board["conversion_90d"] == 100.0


async def test_leads_are_branch_scoped(
    client: AsyncClient, actors: Actors, make_user: MakeUser, other_branch: uuid.UUID
) -> None:
    lead = await client.post(
        f"{API}/leads",
        headers=bearer(actors.owner),
        json={"full_name": "Boshqa", "phone": "+998901112233", "branch_id": str(other_branch)},
    )
    assert lead.status_code == 201, lead.text
    r = await client.get(f"{API}/leads/{lead.json()['id']}", headers=bearer(actors.admin))
    assert r.status_code == 404
    assert (await client.get(f"{API}/leads", headers=bearer(actors.admin))).json()["total"] == 0


async def test_certificates(
    client: AsyncClient, actors: Actors, make_user: MakeUser, branch: uuid.UUID
) -> None:
    s = await assignments_setup(client, actors, make_user, branch)
    weak = await make_user("weak", role="Student", user_type=UserType.STUDENT, branch_id=branch)
    await client.post(
        f"{API}/groups/{s.group_id}/students",
        headers=bearer(actors.admin),
        json={"student_id": str(weak.id)},
    )
    await _mark(client, actors, s.group_id, s.student_id, "present")
    await _mark(client, actors, s.group_id, weak.id, "absent")
    a = await _assignment(client, actors.teacher, s.group_id, max_score=10)
    sub = (await _submit(client, s.student, a["id"], text="Javob")).json()["submissions"][0]
    await client.post(
        f"{API}/submissions/{sub['id']}/grade", headers=bearer(actors.teacher), json={"score": 9}
    )

    rules = await client.get(f"{API}/certificates/rules", headers=bearer(actors.admin))
    assert rules.json() == {"min_attendance": 75, "min_score": 60}
    teacher_rules = await client.put(
        f"{API}/certificates/rules",
        headers=bearer(actors.teacher),
        json={"min_attendance": 50, "min_score": 50},
    )
    assert teacher_rules.status_code == 403

    url = f"{API}/groups/{s.group_id}/certificates"
    cands = {
        c["student"]["id"]: c
        for c in (await client.get(url, headers=bearer(actors.teacher))).json()["candidates"]
    }
    assert cands[str(s.student_id)]["eligible"] is True
    assert cands[str(s.student_id)]["score_percent"] == 90.0
    assert cands[str(weak.id)]["eligible"] is False
    # The batched eligibility numbers match the student's own progress report.
    report = await client.get(
        f"{API}/students/{s.student_id}/progress", headers=bearer(actors.teacher)
    )
    group = report.json()["groups"][0]
    assert cands[str(s.student_id)]["attendance_percent"] == group["attendance"]["percent"]
    assert cands[str(s.student_id)]["score_percent"] == group["homework"]["average_percent"]
    assert cands[str(weak.id)]["attendance_percent"] == 0.0

    ids = [str(s.student_id), str(weak.id)]
    r = await client.post(url, headers=bearer(actors.admin), json={"student_ids": ids})
    assert r.status_code == 201, r.text
    assert len(r.json()["issued"]) == 1
    assert r.json()["skipped"] == {str(weak.id): "NOT_ELIGIBLE"}
    cert = r.json()["issued"][0]
    assert cert["code"].startswith("IM-") and cert["manual"] is False
    r = await client.post(url, headers=bearer(actors.admin), json={"student_ids": ids})
    assert r.json()["skipped"] == {
        str(s.student_id): "ALREADY_ISSUED",
        str(weak.id): "NOT_ELIGIBLE",
    }
    forced = await client.post(
        url, headers=bearer(actors.admin), json={"student_ids": [str(weak.id)], "force": True}
    )
    assert forced.json()["issued"][0]["manual"] is True

    # Public check: no login, lower case and without dashes is fine; minimal data only.
    code = cert["code"]
    v = await client.get(f"{API}/certificates/verify/{code.lower().replace('-', '')}")
    assert v.status_code == 200, v.text
    assert v.json()["valid"] is True and v.json()["student_name"] == "Ali"
    assert v.json()["teacher_name"] and v.json()["document_url"] is None
    assert "student_id" not in v.json() and "id" not in v.json()
    assert (await client.get(f"{API}/certificates/verify/IM-0000-0000")).status_code == 404

    mine = await client.get(f"{API}/me/certificates", headers=bearer(s.student))
    assert [c["code"] for c in mine.json()] == [code]
    notes = await client.get(f"{API}/me/notifications", headers=bearer(s.student))
    assert "certificate.issued" in notes.text

    revoke = await client.post(
        f"{API}/certificates/{cert['id']}/revoke",
        headers=bearer(actors.admin),
        json={"reason": "Xato berilgan"},
    )
    assert revoke.status_code == 200
    v = await client.get(f"{API}/certificates/verify/{code}")
    assert v.json()["valid"] is False and v.json()["revoked"] is True
    assert (await client.get(f"{API}/me/certificates", headers=bearer(s.student))).json() == []
    # Revoked: it can be issued again.
    again = await client.post(
        url, headers=bearer(actors.admin), json={"student_ids": [str(s.student_id)]}
    )
    assert len(again.json()["issued"]) == 1


async def test_verify_is_rate_limited(client: AsyncClient) -> None:
    codes = []
    for _ in range(35):
        r = await client.get(f"{API}/certificates/verify/IM-AAAA-BBBB")
        codes.append(r.status_code)
    assert codes[0] == 404
    assert codes[-1] == 429


async def test_error_monitoring(client: AsyncClient, actors: Actors) -> None:
    report = {
        "kind": "TypeError",
        "message": "x is undefined",
        "stack": "at App (main.js:1:1)",
        "path": "/students/123/progress?phone=998901234567#top",
        "release": "dev",
    }
    r = await client.post(f"{API}/client-errors", json=report)
    assert r.status_code == 204
    evil = await client.post(
        f"{API}/client-errors", json=report, headers={"origin": "https://evil.example"}
    )
    assert evil.status_code == 403
    too_big = await client.post(f"{API}/client-errors", json=report | {"message": "x" * 600})
    assert too_big.status_code == 422

    assert (
        await client.get(f"{API}/system/errors", headers=bearer(actors.teacher))
    ).status_code == 403
    entries = (await client.get(f"{API}/system/errors", headers=bearer(actors.owner))).json()
    assert entries[0]["source"] == "client"
    assert entries[0]["path"] == "/students/123/progress"  # no query string, no fragment
    assert "998901234567" not in str(entries)


async def test_certificate_document(client: AsyncClient, actors: Actors) -> None:
    """The centre's licence picture: only certificate.manage uploads and sets it."""
    url = f"{API}/certificates/document"
    assert (await client.get(url, headers=bearer(actors.admin))).json() == {
        "image_id": None,
        "image_url": None,
    }
    teacher = await client.post(
        f"{API}/media/uploads",
        headers=bearer(actors.teacher),
        json={
            "filename": "a.png",
            "mime_type": "image/png",
            "size": 10,
            "purpose": "certificate_image",
        },
    )
    assert teacher.status_code == 403
    pdf = await client.post(
        f"{API}/media/uploads",
        headers=bearer(actors.admin),
        json={
            "filename": "a.pdf",
            "mime_type": "application/pdf",
            "size": 10,
            "purpose": "certificate_image",
        },
    )
    assert pdf.json()["error"]["code"] == "MEDIA_TYPE_NOT_ALLOWED"

    image = await _upload(
        client,
        actors.admin,
        PNG,
        name="litsenziya.png",
        mime="image/png",
        purpose="certificate_image",
    )
    assert (await _complete(client, actors.admin, image)).status_code == 200
    reward = await _upload(
        client, actors.admin, PNG, name="r.png", mime="image/png", purpose="reward_image"
    )
    await _complete(client, actors.admin, reward)
    wrong = await client.put(
        url, headers=bearer(actors.admin), json={"image_id": reward["media"]["id"]}
    )
    assert wrong.json()["error"]["code"] == "MEDIA_WRONG_PURPOSE"
    forbidden = await client.put(
        url, headers=bearer(actors.teacher), json={"image_id": image["media"]["id"]}
    )
    assert forbidden.status_code == 403

    r = await client.put(url, headers=bearer(actors.admin), json={"image_id": image["media"]["id"]})
    assert r.status_code == 200, r.text
    assert (
        r.json()["image_id"] == image["media"]["id"] and "X-Amz-Signature" in r.json()["image_url"]
    )
    cleared = await client.put(url, headers=bearer(actors.admin), json={"image_id": None})
    assert cleared.json() == {"image_id": None, "image_url": None}
