import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.modules.academics.schemas import PersonBrief

AttendanceStatusLiteral = Literal["present", "absent", "late", "excused"]
MembershipLiteral = Literal["active", "frozen", "left"]

MAX_MARKS = 500


class MarkIn(BaseModel):
    student_id: uuid.UUID
    status: AttendanceStatusLiteral


class DayMarksIn(BaseModel):
    marks: list[MarkIn] = Field(min_length=1, max_length=MAX_MARKS)

    @field_validator("marks")
    @classmethod
    def _unique_students(cls, value: list[MarkIn]) -> list[MarkIn]:
        if len({m.student_id for m in value}) != len(value):
            raise ValueError("Each student may appear only once")
        return value


class AttendanceCounts(BaseModel):
    present: int = 0
    absent: int = 0
    late: int = 0
    excused: int = 0
    # (present + late) / (present + late + absent); excused marks are not counted.
    percent: float | None = None


class DayRosterRow(BaseModel):
    student: PersonBrief
    membership_status: MembershipLiteral | None
    status: AttendanceStatusLiteral | None
    marked_at: dt.datetime | None


class DayAttendanceOut(BaseModel):
    date: dt.date
    today: dt.date
    session_exists: bool
    can_edit: bool
    # Why the day is read-only for this user: DATE_IN_FUTURE, DATE_BEFORE_START,
    # GROUP_CLOSED, EDIT_PAST_FORBIDDEN or NO_PERMISSION.
    locked_reason: str | None
    rows: list[DayRosterRow]


class StudentAttendanceRow(BaseModel):
    student: PersonBrief
    membership_status: MembershipLiteral | None
    # Aligned with GroupAttendanceOut.sessions; None = no mark that day.
    marks: list[AttendanceStatusLiteral | None]
    counts: AttendanceCounts


class GroupAttendanceOut(BaseModel):
    sessions: list[dt.date]  # oldest first
    students: list[StudentAttendanceRow]


class GroupRef(BaseModel):
    id: uuid.UUID
    name: str


class MyMark(BaseModel):
    date: dt.date
    status: AttendanceStatusLiteral


class MyGroupAttendance(BaseModel):
    group: GroupRef
    counts: AttendanceCounts
    marks: list[MyMark]  # newest first
