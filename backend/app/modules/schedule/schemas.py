import uuid
from datetime import date, time
from typing import Literal, Self

from pydantic import BaseModel, Field, field_validator, model_validator

from app.modules.academics.schemas import (
    GroupStatusLiteral,
    PersonBrief,
    ScheduleSlot,
    clean_room,
)


class GroupRef(BaseModel):
    id: uuid.UUID
    name: str


class Clash(BaseModel):
    """Two groups that need the same teacher or room at overlapping times."""

    kind: Literal["teacher", "room"]
    weekday: int
    start_time: time
    end_time: time
    first: GroupRef
    second: GroupRef


class TimetableGroup(BaseModel):
    id: uuid.UUID
    name: str
    course_title: str
    teacher: PersonBrief
    branch_id: uuid.UUID
    room: str | None
    status: GroupStatusLiteral
    start_date: date
    end_date: date | None
    schedule: list[ScheduleSlot]


class Timetable(BaseModel):
    groups: list[TimetableGroup]
    clashes: list[Clash]


class ClashCheck(BaseModel):
    """A group's planned timetable, checked before saving (the group may not exist yet)."""

    group_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    teacher_id: uuid.UUID
    room: str | None = Field(default=None, max_length=64)
    schedule: list[ScheduleSlot] = Field(default_factory=list, max_length=14)
    start_date: date
    end_date: date | None = None

    _room = field_validator("room")(lambda v: clean_room(v))

    @model_validator(mode="after")
    def _dates(self) -> Self:
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date must not be before start_date")
        return self
