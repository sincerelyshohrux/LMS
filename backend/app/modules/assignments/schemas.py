import uuid
from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, field_validator

from app.modules.academics.schemas import PersonBrief
from app.modules.media.schemas import MediaOut

SubmissionTypeLiteral = Literal["file", "text", "link"]
SubmissionStatusLiteral = Literal["submitted", "returned", "graded"]
# What the teacher or student sees for one student: no submission yet, or the latest status.
StudentStateLiteral = Literal["not_submitted", "submitted", "returned", "graded"]

MAX_ATTACHMENTS = 10
MAX_SUBMISSION_FILES = 10


def _unique(ids: list[uuid.UUID]) -> list[uuid.UUID]:
    return list(dict.fromkeys(ids))


class AssignmentCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=50_000)
    lesson_id: uuid.UUID | None = None
    deadline: AwareDatetime
    max_score: int = Field(ge=1, le=1000)
    submission_type: SubmissionTypeLiteral
    allow_late: bool = False
    attachment_ids: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_ATTACHMENTS)

    @field_validator("attachment_ids")
    @classmethod
    def _dedupe(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        return _unique(value)


class AssignmentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=50_000)
    lesson_id: uuid.UUID | None = None
    clear_lesson: bool = False
    deadline: AwareDatetime | None = None
    max_score: int | None = Field(default=None, ge=1, le=1000)
    submission_type: SubmissionTypeLiteral | None = None
    allow_late: bool | None = None
    attachment_ids: list[uuid.UUID] | None = Field(default=None, max_length=MAX_ATTACHMENTS)

    @field_validator("attachment_ids")
    @classmethod
    def _dedupe(cls, value: list[uuid.UUID] | None) -> list[uuid.UUID] | None:
        return None if value is None else _unique(value)


class LessonRef(BaseModel):
    id: uuid.UUID
    title: str


class AssignmentOut(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    group_name: str
    lesson: LessonRef | None
    title: str
    description: str
    deadline: datetime
    max_score: int
    submission_type: SubmissionTypeLiteral
    allow_late: bool
    created_at: datetime
    attachments: list[MediaOut] = []
    # Staff counters (latest versions of current members).
    students_total: int = 0
    submitted_count: int = 0
    graded_count: int = 0


class SubmissionOut(BaseModel):
    id: uuid.UUID
    assignment_id: uuid.UUID
    student: PersonBrief
    version: int
    text: str | None
    link: str | None
    files: list[MediaOut]
    submitted_at: datetime
    is_late: bool
    status: SubmissionStatusLiteral
    score: int | None
    feedback: str | None
    graded_by: PersonBrief | None
    graded_at: datetime | None


class StudentSubmissionRow(BaseModel):
    """One row of the teacher's per-assignment table."""

    student: PersonBrief
    membership_status: Literal["active", "frozen", "left"]
    state: StudentStateLiteral
    versions: int
    latest: SubmissionOut | None


class PendingSubmission(BaseModel):
    """Teacher queue item: a latest version waiting for a grade."""

    submission: SubmissionOut
    assignment: LessonRef
    group: LessonRef
    max_score: int


class GradeIn(BaseModel):
    score: int = Field(ge=0, le=1000)
    feedback: str | None = Field(default=None, max_length=10_000)


class ReturnIn(BaseModel):
    feedback: str = Field(min_length=1, max_length=10_000)

    @field_validator("feedback")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Feedback is required")
        return value.strip()


class SubmissionCreate(BaseModel):
    text: str | None = Field(default=None, max_length=50_000)
    link: str | None = Field(default=None, max_length=2000)
    file_ids: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_SUBMISSION_FILES)

    @field_validator("file_ids")
    @classmethod
    def _dedupe(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        return _unique(value)

    @field_validator("link")
    @classmethod
    def _http_link(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        value = value.strip()
        if not value.lower().startswith(("http://", "https://")) or " " in value:
            raise ValueError("Link must start with http:// or https://")
        return value

    @field_validator("text")
    @classmethod
    def _blank_text(cls, value: str | None) -> str | None:
        return value if value and value.strip() else None


class MyAssignmentOut(AssignmentOut):
    """Student view: the assignment plus the student's own state."""

    state: StudentStateLiteral
    score: int | None = None
    can_submit: bool
    # Why submitting is closed, when it is: DEADLINE_PASSED, ALREADY_GRADED, GROUP_CLOSED.
    blocked_reason: str | None = None


class MyAssignmentDetail(MyAssignmentOut):
    submissions: list[SubmissionOut]  # newest first
