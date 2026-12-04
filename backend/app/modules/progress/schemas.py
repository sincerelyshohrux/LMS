import datetime as dt
import uuid

from pydantic import BaseModel

from app.modules.academics.schemas import PersonBrief
from app.modules.audit.schemas import Ratio


class ScoreSummary(BaseModel):
    """Work that was due, how much of it was done, and the average result in percent."""

    due: int
    done: int
    graded: int
    average_percent: float | None


class GroupProgress(BaseModel):
    group_id: uuid.UUID
    group_name: str
    course_title: str
    group_status: str
    membership_status: str
    attendance: Ratio
    homework: ScoreSummary
    quizzes: ScoreSummary
    coins_earned: int


class MonthProgress(BaseModel):
    month: dt.date
    attendance: float | None
    homework: float | None
    quizzes: float | None


class StudentProgress(BaseModel):
    student: PersonBrief
    generated_at: dt.datetime
    groups: list[GroupProgress]
    months: list[MonthProgress]
