import datetime as dt
import uuid

from pydantic import BaseModel, Field, field_validator

from app.modules.academics.schemas import PersonBrief


class CertificateRules(BaseModel):
    """Who earns a certificate automatically; staff may still issue one by hand."""

    min_attendance: int = Field(75, ge=0, le=100)
    # Average of the homework and quiz averages (whichever exist).
    min_score: int = Field(60, ge=0, le=100)


class CertificateOut(BaseModel):
    id: uuid.UUID
    code: str
    student: PersonBrief | None
    student_name: str
    course_title: str
    group_id: uuid.UUID
    group_name: str
    teacher_name: str | None
    attendance_percent: float | None
    score_percent: float | None
    manual: bool
    issued_at: dt.datetime
    issued_by: PersonBrief | None
    revoked_at: dt.datetime | None
    revoke_reason: str | None
    document_url: str | None


class CertificateDocument(BaseModel):
    """The centre's own licence/accreditation picture shown on every certificate."""

    image_id: uuid.UUID | None = None
    image_url: str | None = None


class DocumentIn(BaseModel):
    image_id: uuid.UUID | None


class Candidate(BaseModel):
    student: PersonBrief
    membership_status: str
    attendance_percent: float | None
    score_percent: float | None
    eligible: bool
    certificate: CertificateOut | None


class GroupCertificates(BaseModel):
    rules: CertificateRules
    candidates: list[Candidate]


class IssueIn(BaseModel):
    student_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    # Issue even to students who did not meet the rules.
    force: bool = False


class IssueOut(BaseModel):
    issued: list[CertificateOut]
    # Student id -> why no certificate was issued (NOT_ELIGIBLE, ALREADY_ISSUED, NOT_MEMBER).
    skipped: dict[str, str]


class RevokeIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)

    @field_validator("reason")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class VerifyOut(BaseModel):
    """What anyone may learn from a certificate code (no ids, no contact details)."""

    valid: bool
    code: str
    student_name: str
    course_title: str
    group_name: str
    teacher_name: str | None
    issued_at: dt.datetime
    revoked: bool
    # The centre's own licence or accreditation picture printed next to the QR code.
    document_url: str | None
