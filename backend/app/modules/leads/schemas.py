import datetime as dt
import uuid
from typing import Literal, Self

from pydantic import BaseModel, Field, field_validator, model_validator

from app.modules.academics.schemas import PersonBrief
from app.modules.users.schemas import UserCreatedOut, _phone, _username

LeadStatusLiteral = Literal["new", "contacted", "trial", "enrolled", "lost"]
LeadSourceLiteral = Literal[
    "instagram", "telegram", "referral", "walk_in", "call", "website", "other"
]


def _text(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


class LeadCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    phone: str
    branch_id: uuid.UUID | None = None
    course_id: uuid.UUID | None = None
    source: LeadSourceLiteral = "other"
    note: str = Field("", max_length=2000)
    assigned_to: uuid.UUID | None = None

    @field_validator("phone")
    @classmethod
    def _norm_phone(cls, v: str) -> str:
        phone = _phone(v)
        if phone is None:
            raise ValueError("Phone is required")
        return phone

    @field_validator("full_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class LeadUpdate(BaseModel):
    full_name: str | None = Field(None, min_length=2, max_length=200)
    phone: str | None = None
    course_id: uuid.UUID | None = None
    clear_course: bool = False
    source: LeadSourceLiteral | None = None
    note: str | None = Field(None, max_length=2000)
    assigned_to: uuid.UUID | None = None
    clear_assigned: bool = False
    trial_group_id: uuid.UUID | None = None
    trial_date: dt.date | None = None
    clear_trial: bool = False

    _norm_phone = field_validator("phone")(_phone)


class LeadStatusIn(BaseModel):
    """Move a lead to another status (not "enrolled": that is done by converting it)."""

    status: Literal["new", "contacted", "trial", "lost"]
    note: str | None = Field(None, max_length=2000)
    lost_reason: str | None = Field(None, max_length=300)

    _clean = field_validator("note", "lost_reason")(_text)

    @model_validator(mode="after")
    def _reason(self) -> Self:
        if self.status == "lost" and not self.lost_reason:
            raise ValueError("A lost lead needs a reason")
        return self


class LeadNoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)

    @field_validator("text")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Note is empty")
        return v


class LeadConvertIn(BaseModel):
    """Create the student account for this lead (phone from the lead unless changed)."""

    full_name: str | None = Field(None, min_length=2, max_length=200)
    phone: str | None = None
    username: str | None = None
    group_id: uuid.UUID | None = None

    _norm_phone = field_validator("phone")(_phone)
    _norm_username = field_validator("username")(_username)


class Ref(BaseModel):
    id: uuid.UUID
    name: str


class LeadOut(BaseModel):
    id: uuid.UUID
    full_name: str
    phone: str
    branch_id: uuid.UUID
    course: Ref | None
    status: LeadStatusLiteral
    source: LeadSourceLiteral
    note: str
    trial_group: Ref | None
    trial_date: dt.date | None
    assigned_to: PersonBrief | None
    lost_reason: str | None
    student_id: uuid.UUID | None
    created_by: PersonBrief | None
    created_at: dt.datetime
    updated_at: dt.datetime


class LeadEventOut(BaseModel):
    id: uuid.UUID
    kind: Literal["created", "status", "note"]
    from_status: LeadStatusLiteral | None
    to_status: LeadStatusLiteral | None
    text: str | None
    created_by: PersonBrief | None
    created_at: dt.datetime


class LeadDetail(LeadOut):
    events: list[LeadEventOut]


class LeadBoard(BaseModel):
    """Counts per status for the filtered leads (the status filter itself is ignored)."""

    counts: dict[LeadStatusLiteral, int]
    # Enrolled / (all leads created in the last 90 days), percent.
    conversion_90d: float | None


class LeadConverted(BaseModel):
    lead: LeadDetail
    created: UserCreatedOut
    # Set when a group was requested but the student could not be added to it.
    group_error: str | None = None
