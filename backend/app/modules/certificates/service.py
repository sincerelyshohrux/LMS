"""Certificates (see models.py).

- Rules live in center_settings ("certificate_rules"), edited by certificate.manage.
- A member is eligible when attendance >= min_attendance and the average result
  (mean of the homework and quiz averages that exist) >= min_score. With no attendance or
  no graded work at all, they are not eligible (staff can still force it).
- Certificates are issued for planned/active/finished groups the caller may access.
- The public check by code reveals only the names on the certificate and its dates; it is
  rate-limited per IP.
- The centre may upload its own licence/accreditation picture ("certificate_document");
  it is printed next to the QR code on every certificate.
"""

import secrets
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import diff, record_audit
from app.core.config import get_settings
from app.core.errors import BadRequest, Conflict, NotFound
from app.core.permissions import Principal
from app.core.scope import can_access_group
from app.modules.academics.groups import assert_student, get_group
from app.modules.academics.models import Course, Group, GroupStatus, GroupStudent
from app.modules.academics.schemas import PersonBrief
from app.modules.certificates.models import Certificate
from app.modules.certificates.schemas import (
    Candidate,
    CertificateDocument,
    CertificateOut,
    CertificateRules,
    DocumentIn,
    GroupCertificates,
    IssueIn,
    IssueOut,
    RevokeIn,
    VerifyOut,
)
from app.modules.media.models import MediaFile, MediaPurpose, MediaStatus
from app.modules.media.storage import get_storage
from app.modules.notifications.models import NotificationKind
from app.modules.notifications.service import notify
from app.modules.progress.service import progress_for
from app.modules.rewards.models import CenterSetting
from app.modules.users.models import User

RULES_KEY = "certificate_rules"
DOCUMENT_KEY = "certificate_document"
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I
ISSUABLE = (GroupStatus.PLANNED, GroupStatus.ACTIVE, GroupStatus.FINISHED)


def new_code() -> str:
    """e.g. "IM-7KQ2-9XHD" (~40 bits of randomness)."""
    raw = "".join(secrets.choice(_ALPHABET) for _ in range(8))
    return f"IM-{raw[:4]}-{raw[4:]}"


def normalize_code(code: str) -> str:
    cleaned = "".join(ch for ch in code.upper() if ch.isalnum())
    if cleaned.startswith("IM"):
        cleaned = cleaned[2:]
    return f"IM-{cleaned[:4]}-{cleaned[4:8]}" if len(cleaned) == 8 else ""


async def get_rules(session: AsyncSession) -> CertificateRules:
    setting = await session.get(CenterSetting, RULES_KEY)
    if setting is None or not isinstance(setting.value, dict):
        return CertificateRules()
    return CertificateRules.model_validate(setting.value)


async def set_rules(
    session: AsyncSession, principal: Principal, data: CertificateRules
) -> CertificateRules:
    before = await get_rules(session)
    value = data.model_dump()
    await session.execute(
        insert(CenterSetting)
        .values(key=RULES_KEY, value=value, updated_by=principal.id)
        .on_conflict_do_update(
            index_elements=[CenterSetting.key],
            set_={"value": value, "updated_by": principal.id, "updated_at": func.now()},
        )
    )
    changes = diff(before.model_dump(), value)
    if changes["after"]:
        record_audit(
            session,
            actor_id=principal.id,
            action="certificate.rules",
            entity_type="center_setting",
            entity_id=RULES_KEY,
            changes=changes,
        )
    await session.commit()
    return data


async def _document_media(session: AsyncSession) -> MediaFile | None:
    setting = await session.get(CenterSetting, DOCUMENT_KEY)
    raw = setting.value.get("image_id") if setting and isinstance(setting.value, dict) else None
    if not raw:
        return None
    media = await session.get(MediaFile, uuid.UUID(str(raw)))
    return media if media is not None and media.status == MediaStatus.READY else None


def _media_url(media: MediaFile | None) -> str | None:
    if media is None:
        return None
    return get_storage().presign_get(
        media.key,
        content_type=media.mime_type,
        disposition="inline",
        expires=get_settings().media_download_url_ttl_seconds,
    )


async def document_url(session: AsyncSession) -> str | None:
    return _media_url(await _document_media(session))


async def get_document(session: AsyncSession) -> CertificateDocument:
    media = await _document_media(session)
    return CertificateDocument(image_id=media.id if media else None, image_url=_media_url(media))


async def set_document(
    session: AsyncSession, principal: Principal, data: DocumentIn
) -> CertificateDocument:
    if data.image_id is not None:
        media = await session.get(MediaFile, data.image_id)
        if media is None or media.status != MediaStatus.READY:
            raise NotFound("MEDIA_NOT_FOUND", "File not found")
        if media.purpose != MediaPurpose.CERTIFICATE_IMAGE:
            raise BadRequest("MEDIA_WRONG_PURPOSE", "This file cannot be used here")
    before = await _document_media(session)
    value = {"image_id": str(data.image_id) if data.image_id else None}
    await session.execute(
        insert(CenterSetting)
        .values(key=DOCUMENT_KEY, value=value, updated_by=principal.id)
        .on_conflict_do_update(
            index_elements=[CenterSetting.key],
            set_={"value": value, "updated_by": principal.id, "updated_at": func.now()},
        )
    )
    record_audit(
        session,
        actor_id=principal.id,
        action="certificate.document",
        entity_type="center_setting",
        entity_id=DOCUMENT_KEY,
        changes={"before": {"image_id": str(before.id) if before else None}, "after": value},
    )
    await session.commit()
    return await get_document(session)


def _score(homework: float | None, quizzes: float | None) -> float | None:
    parts = [p for p in (homework, quizzes) if p is not None]
    return round(sum(parts) / len(parts), 1) if parts else None


def eligible(rules: CertificateRules, attendance: float | None, score: float | None) -> bool:
    return (
        attendance is not None
        and score is not None
        and attendance >= rules.min_attendance
        and score >= rules.min_score
    )


async def _outs(session: AsyncSession, certs: Sequence[Certificate]) -> list[CertificateOut]:
    ids = {x for c in certs for x in (c.student_id, c.issued_by) if x}
    people = (
        {u.id: u for u in await session.scalars(select(User).where(User.id.in_(ids)))}
        if ids
        else {}
    )
    document = await document_url(session) if certs else None

    def brief(uid: uuid.UUID | None) -> PersonBrief | None:
        user = people.get(uid) if uid else None
        return PersonBrief.model_validate(user) if user else None

    return [
        CertificateOut(
            id=c.id,
            code=c.code,
            student=brief(c.student_id),
            student_name=c.student_name,
            course_title=c.course_title,
            group_id=c.group_id,
            group_name=c.group_name,
            teacher_name=c.teacher_name,
            attendance_percent=c.attendance_percent,
            score_percent=c.score_percent,
            manual=c.manual,
            issued_at=c.issued_at,
            issued_by=brief(c.issued_by),
            revoked_at=c.revoked_at,
            revoke_reason=c.revoke_reason,
            document_url=document,
        )
        for c in certs
    ]


async def _results(
    session: AsyncSession, group: Group, students: Sequence[User]
) -> dict[uuid.UUID, tuple[float | None, float | None]]:
    out: dict[uuid.UUID, tuple[float | None, float | None]] = {}
    for student in students:
        progress = await progress_for(session, student, group.id)
        if progress is None:
            out[student.id] = (None, None)
            continue
        out[student.id] = (
            progress.attendance.percent,
            _score(progress.homework.average_percent, progress.quizzes.average_percent),
        )
    return out


async def group_certificates(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID
) -> GroupCertificates:
    group = await get_group(session, principal, group_id)
    rules = await get_rules(session)
    rows = (
        await session.execute(
            select(GroupStudent, User)
            .join(User, User.id == GroupStudent.student_id)
            .where(GroupStudent.group_id == group.id)
            .order_by(User.full_name)
        )
    ).all()
    results = await _results(session, group, [u for _, u in rows])
    certs = list(
        (
            await session.scalars(
                select(Certificate).where(
                    Certificate.group_id == group.id, Certificate.revoked_at.is_(None)
                )
            )
        ).all()
    )
    by_student = {c.student_id: o for c, o in zip(certs, await _outs(session, certs), strict=True)}
    return GroupCertificates(
        rules=rules,
        candidates=[
            Candidate(
                student=PersonBrief.model_validate(u),
                membership_status=m.status,
                attendance_percent=results[u.id][0],
                score_percent=results[u.id][1],
                eligible=eligible(rules, *results[u.id]),
                certificate=by_student.get(u.id),
            )
            for m, u in rows
        ],
    )


async def issue(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID, data: IssueIn
) -> IssueOut:
    group = await get_group(session, principal, group_id)
    if group.status not in ISSUABLE:
        raise Conflict("GROUP_ARCHIVED", "Certificates cannot be issued for an archived group")
    course = await session.get(Course, group.course_id)
    teacher = await session.get(User, group.teacher_id)
    rules = await get_rules(session)
    wanted = list(dict.fromkeys(data.student_ids))
    members = {
        u.id: u
        for u in await session.scalars(
            select(User)
            .join(GroupStudent, GroupStudent.student_id == User.id)
            .where(GroupStudent.group_id == group.id, User.id.in_(wanted))
        )
    }
    already = set(
        await session.scalars(
            select(Certificate.student_id).where(
                Certificate.group_id == group.id,
                Certificate.student_id.in_(wanted),
                Certificate.revoked_at.is_(None),
            )
        )
    )
    results = await _results(session, group, list(members.values()))
    skipped: dict[str, str] = {}
    created: list[Certificate] = []
    now = datetime.now(UTC)
    for sid in wanted:
        student = members.get(sid)
        if student is None:
            skipped[str(sid)] = "NOT_MEMBER"
            continue
        if sid in already:
            skipped[str(sid)] = "ALREADY_ISSUED"
            continue
        attendance, score = results[sid]
        ok = eligible(rules, attendance, score)
        if not ok and not data.force:
            skipped[str(sid)] = "NOT_ELIGIBLE"
            continue
        cert = Certificate(
            code=new_code(),
            student_id=sid,
            group_id=group.id,
            student_name=student.full_name,
            course_title=course.title if course else "",
            group_name=group.name,
            teacher_name=teacher.full_name if teacher else None,
            attendance_percent=attendance,
            score_percent=score,
            manual=not ok,
            issued_at=now,
            issued_by=principal.id,
        )
        session.add(cert)
        created.append(cert)
    await session.flush()
    for cert in created:
        record_audit(
            session,
            actor_id=principal.id,
            action="certificate.issue",
            entity_type="certificate",
            entity_id=cert.id,
            branch_id=group.branch_id,
            changes={"student_id": str(cert.student_id), "code": cert.code, "manual": cert.manual},
        )
        notify(
            session,
            [cert.student_id],
            NotificationKind.CERTIFICATE_ISSUED,
            {"course": cert.course_title, "group": cert.group_name},
            f"/cabinet/certificates/{cert.id}",
        )
    await session.commit()
    return IssueOut(issued=await _outs(session, created), skipped=skipped)


async def _staff_cert(
    session: AsyncSession, principal: Principal, cert_id: uuid.UUID
) -> tuple[Certificate, Group]:
    cert = await session.get(Certificate, cert_id)
    group = await session.get(Group, cert.group_id) if cert else None
    if cert is None or group is None or not can_access_group(principal, group):
        raise NotFound("CERTIFICATE_NOT_FOUND", "Certificate not found")
    return cert, group


async def get_certificate(
    session: AsyncSession, principal: Principal, cert_id: uuid.UUID
) -> CertificateOut:
    cert, _ = await _staff_cert(session, principal, cert_id)
    return (await _outs(session, [cert]))[0]


async def revoke(
    session: AsyncSession, principal: Principal, cert_id: uuid.UUID, data: RevokeIn
) -> CertificateOut:
    cert, group = await _staff_cert(session, principal, cert_id)
    if cert.revoked_at is not None:
        raise Conflict("CERTIFICATE_REVOKED", "The certificate is already revoked")
    cert.revoked_at = datetime.now(UTC)
    cert.revoked_by = principal.id
    cert.revoke_reason = data.reason
    record_audit(
        session,
        actor_id=principal.id,
        action="certificate.revoke",
        entity_type="certificate",
        entity_id=cert.id,
        branch_id=group.branch_id,
        changes={"code": cert.code, "reason": data.reason},
    )
    await session.commit()
    await session.refresh(cert)
    return (await _outs(session, [cert]))[0]


async def my_certificates(session: AsyncSession, principal: Principal) -> list[CertificateOut]:
    student = assert_student(principal)
    certs = (
        await session.scalars(
            select(Certificate)
            .where(Certificate.student_id == student.id, Certificate.revoked_at.is_(None))
            .order_by(Certificate.issued_at.desc())
        )
    ).all()
    return await _outs(session, certs)


async def my_certificate(
    session: AsyncSession, principal: Principal, cert_id: uuid.UUID
) -> CertificateOut:
    student = assert_student(principal)
    cert = await session.get(Certificate, cert_id)
    if cert is None or cert.student_id != student.id or cert.revoked_at is not None:
        raise NotFound("CERTIFICATE_NOT_FOUND", "Certificate not found")
    return (await _outs(session, [cert]))[0]


async def verify(session: AsyncSession, code: str) -> VerifyOut:
    normalized = normalize_code(code)
    cert = (
        await session.scalar(select(Certificate).where(Certificate.code == normalized))
        if normalized
        else None
    )
    if cert is None:
        raise NotFound("CERTIFICATE_NOT_FOUND", "No certificate with this code")
    return VerifyOut(
        valid=cert.revoked_at is None,
        code=cert.code,
        student_name=cert.student_name,
        course_title=cert.course_title,
        group_name=cert.group_name,
        teacher_name=cert.teacher_name,
        issued_at=cert.issued_at,
        revoked=cert.revoked_at is not None,
        document_url=await document_url(session),
    )
