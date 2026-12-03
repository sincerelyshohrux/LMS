import uuid
from datetime import date, datetime, time
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

GroupStatusLiteral = Literal["planned", "active", "finished", "archived"]
MembershipStatusLiteral = Literal["active", "frozen", "left"]

# ---------------------------------------------------------------------------
# Courses, modules, lessons
# ---------------------------------------------------------------------------


class CourseCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    duration_months: int | None = Field(default=None, ge=1, le=60)


class CourseUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    duration_months: int | None = Field(default=None, ge=1, le=60)
    is_active: bool | None = None


class CourseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None
    duration_months: int | None
    is_active: bool
    created_at: datetime
    modules_count: int = 0
    lessons_count: int = 0
    groups_count: int = 0


class LessonBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    position: int


class ModuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    position: int
    lessons: list[LessonBrief]


class CourseDetail(CourseOut):
    modules: list[ModuleOut]


class ModuleCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ModuleUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class LessonCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(default="", max_length=100_000)


class LessonUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: str | None = Field(default=None, max_length=100_000)


class LessonOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    module_id: uuid.UUID
    title: str
    content: str
    position: int
    updated_at: datetime


class ReorderIn(BaseModel):
    """The complete list of child ids in the new order."""

    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)

    @field_validator("ids")
    @classmethod
    def _unique(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(set(value)) != len(value):
            raise ValueError("ids must be unique")
        return value


# ---------------------------------------------------------------------------
# Groups
# ---------------------------------------------------------------------------


class ScheduleSlot(BaseModel):
    weekday: int = Field(ge=1, le=7, description="ISO weekday: 1 = Monday, 7 = Sunday")
    start_time: time = Field(description="Local Asia/Tashkent wall-clock time")
    duration_minutes: int = Field(ge=15, le=600)

    @field_validator("start_time")
    @classmethod
    def _no_tz(cls, value: time) -> time:
        return value.replace(tzinfo=None, second=0, microsecond=0)


def _check_schedule(slots: list[ScheduleSlot] | None) -> None:
    if slots is None:
        return
    keys = [(s.weekday, s.start_time) for s in slots]
    if len(set(keys)) != len(keys):
        raise ValueError("Duplicate schedule slot")


def clean_room(value: str | None) -> str | None:
    if value is None:
        return None
    value = " ".join(value.split())
    return value or None


# Whole so'm; generous upper bound against typos with extra zeros.
MAX_MONTHLY_FEE = 100_000_000


class GroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    course_id: uuid.UUID
    teacher_id: uuid.UUID
    branch_id: uuid.UUID | None = None
    schedule: list[ScheduleSlot] = Field(default_factory=list, max_length=14)
    start_date: date
    end_date: date | None = None
    monthly_fee: int = Field(default=0, ge=0, le=MAX_MONTHLY_FEE)
    room: str | None = Field(default=None, max_length=64)

    _room = field_validator("room")(lambda v: clean_room(v))

    @model_validator(mode="after")
    def _validate(self) -> Self:
        _check_schedule(self.schedule)
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date must not be before start_date")
        return self


class GroupUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    teacher_id: uuid.UUID | None = None
    schedule: list[ScheduleSlot] | None = Field(default=None, max_length=14)
    start_date: date | None = None
    end_date: date | None = None
    status: GroupStatusLiteral | None = None
    monthly_fee: int | None = Field(default=None, ge=0, le=MAX_MONTHLY_FEE)
    room: str | None = Field(default=None, max_length=64)

    _room = field_validator("room")(lambda v: clean_room(v))

    @model_validator(mode="after")
    def _validate(self) -> Self:
        _check_schedule(self.schedule)
        return self


class PersonBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str


class CourseBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str


class GroupOut(BaseModel):
    id: uuid.UUID
    name: str
    branch_id: uuid.UUID
    course: CourseBrief
    teacher: PersonBrief
    schedule: list[ScheduleSlot]
    start_date: date
    end_date: date | None
    status: GroupStatusLiteral
    monthly_fee: int
    room: str | None = None
    students_count: int
    released_count: int
    lessons_total: int
    created_at: datetime


class MemberAdd(BaseModel):
    student_id: uuid.UUID


class MemberUpdate(BaseModel):
    status: MembershipStatusLiteral


class MemberOut(BaseModel):
    id: uuid.UUID
    student: PersonBrief
    status: MembershipStatusLiteral
    joined_at: datetime
    left_at: datetime | None


class ReleaseIn(BaseModel):
    lesson_id: uuid.UUID


class GroupLessonOut(BaseModel):
    """A course lesson as seen from a group: whether and when it was released."""

    id: uuid.UUID
    module_id: uuid.UUID
    module_title: str
    title: str
    released_at: datetime | None


class StudentProgress(BaseModel):
    student: PersonBrief
    status: MembershipStatusLiteral
    completed: int
    percent: int


class GroupProgress(BaseModel):
    released: int
    lessons_total: int
    # Plan: one lesson per scheduled session since start_date (SPEC FIX-25).
    expected: int
    students: list[StudentProgress]


# ---------------------------------------------------------------------------
# Student cabinet
# ---------------------------------------------------------------------------


class MyGroupOut(BaseModel):
    id: uuid.UUID
    name: str
    course: CourseBrief
    teacher: PersonBrief
    schedule: list[ScheduleSlot]
    room: str | None = None
    group_status: GroupStatusLiteral
    membership_status: MembershipStatusLiteral
    released: int
    completed: int


class MyLessonBrief(BaseModel):
    id: uuid.UUID
    module_title: str
    title: str
    released_at: datetime
    completed: bool


class MyLessonOut(BaseModel):
    id: uuid.UUID
    module_title: str
    title: str
    content: str
    completed: bool
