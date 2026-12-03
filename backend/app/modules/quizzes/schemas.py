import datetime as dt
import uuid
from typing import Any, Literal, Self

from pydantic import AwareDatetime, BaseModel, Field, field_validator, model_validator

from app.modules.academics.schemas import PersonBrief

QuizStatusLiteral = Literal["draft", "published"]
QuestionKindLiteral = Literal["single", "multiple", "text"]
RevealLiteral = Literal["never", "after_close", "immediately"]
# Student-facing state of a quiz.
MyQuizStateLiteral = Literal["upcoming", "open", "in_progress", "done", "closed"]

MAX_QUESTIONS = 100
MAX_OPTIONS = 10


def _text(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("Must not be blank")
    return value


class QuizSettings(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=20_000)
    opens_at: AwareDatetime | None = None
    closes_at: AwareDatetime
    time_limit_minutes: int | None = Field(default=None, ge=1, le=600)
    max_attempts: int = Field(default=1, ge=1, le=20)
    shuffle_questions: bool = False
    reveal: RevealLiteral = "after_close"

    @model_validator(mode="after")
    def _window(self) -> Self:
        if self.opens_at is not None and self.opens_at >= self.closes_at:
            raise ValueError("opens_at must be before closes_at")
        return self


class QuizUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=20_000)
    opens_at: AwareDatetime | None = None
    closes_at: AwareDatetime | None = None
    time_limit_minutes: int | None = Field(default=None, ge=1, le=600)
    max_attempts: int | None = Field(default=None, ge=1, le=20)
    shuffle_questions: bool | None = None
    reveal: RevealLiteral | None = None


class OptionIn(BaseModel):
    id: str | None = Field(default=None, pattern=r"^[a-z0-9]{1,16}$")
    text: str = Field(min_length=1, max_length=1000)
    correct: bool = False

    @field_validator("text")
    @classmethod
    def _strip(cls, value: str) -> str:
        return _text(value)


class QuestionIn(BaseModel):
    kind: QuestionKindLiteral
    prompt: str = Field(min_length=1, max_length=5000)
    points: int = Field(default=1, ge=1, le=100)
    options: list[OptionIn] = Field(default_factory=list, max_length=MAX_OPTIONS)
    accepted_answers: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("prompt")
    @classmethod
    def _prompt(cls, value: str) -> str:
        return _text(value)

    @field_validator("accepted_answers")
    @classmethod
    def _answers(cls, value: list[str]) -> list[str]:
        cleaned = [v.strip() for v in value if v.strip()]
        if any(len(v) > 200 for v in cleaned):
            raise ValueError("Accepted answers are at most 200 characters")
        return list(dict.fromkeys(cleaned))

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if self.kind == "text":
            if not self.accepted_answers:
                raise ValueError("A text question needs at least one accepted answer")
            self.options = []
            return self
        self.accepted_answers = []
        if len(self.options) < 2:
            raise ValueError("A choice question needs at least two options")
        correct = sum(o.correct for o in self.options)
        if self.kind == "single" and correct != 1:
            raise ValueError("A single-choice question needs exactly one correct option")
        if self.kind == "multiple" and correct < 1:
            raise ValueError("A multiple-choice question needs at least one correct option")
        ids = [o.id for o in self.options if o.id]
        if len(ids) != len(set(ids)):
            raise ValueError("Option ids must be unique")
        return self


class QuestionsIn(BaseModel):
    questions: list[QuestionIn] = Field(max_length=MAX_QUESTIONS)


class OptionOut(BaseModel):
    id: str
    text: str
    correct: bool | None = None  # hidden from students until answers are revealed


class QuestionOut(BaseModel):
    id: uuid.UUID
    position: int
    kind: QuestionKindLiteral
    prompt: str
    points: int
    options: list[OptionOut]
    accepted_answers: list[str] | None = None  # staff, or revealed


class QuizOut(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    group_name: str
    title: str
    description: str
    opens_at: dt.datetime | None
    closes_at: dt.datetime
    time_limit_minutes: int | None
    max_attempts: int
    shuffle_questions: bool
    reveal: RevealLiteral
    status: QuizStatusLiteral
    published_at: dt.datetime | None
    questions_count: int
    max_score: int
    created_at: dt.datetime
    # Staff counters: students with at least one finished attempt / current members.
    students_done: int = 0
    students_total: int = 0


class QuizDetail(QuizOut):
    questions: list[QuestionOut]


class AttemptBrief(BaseModel):
    id: uuid.UUID
    attempt_no: int
    started_at: dt.datetime
    expires_at: dt.datetime
    submitted_at: dt.datetime | None
    score: int | None
    max_score: int


class QuestionResult(BaseModel):
    question_id: uuid.UUID
    answer: Any
    correct: bool
    points: int  # earned


class AttemptOut(AttemptBrief):
    quiz_id: uuid.UUID
    student: PersonBrief
    questions: list[QuestionOut]  # in the order shown to the student
    answers: dict[str, Any]
    # Per-question results: staff always, students once answers are revealed.
    results: list[QuestionResult] | None = None
    server_time: dt.datetime


class StudentResultRow(BaseModel):
    student: PersonBrief
    membership_status: Literal["active", "frozen", "left"] | None
    attempts: int
    best_score: int | None
    last_submitted_at: dt.datetime | None
    in_progress: bool
    best_attempt_id: uuid.UUID | None


class AnswersIn(BaseModel):
    answers: dict[uuid.UUID, Any] = Field(default_factory=dict)

    @field_validator("answers")
    @classmethod
    def _shape(cls, value: dict[uuid.UUID, Any]) -> dict[uuid.UUID, Any]:
        if len(value) > MAX_QUESTIONS:
            raise ValueError("Too many answers")
        for answer in value.values():
            if answer is None or isinstance(answer, str):
                if isinstance(answer, str) and len(answer) > 1000:
                    raise ValueError("Answer too long")
            elif isinstance(answer, list):
                if len(answer) > MAX_OPTIONS or not all(isinstance(a, str) for a in answer):
                    raise ValueError("Invalid answer")
            else:
                raise ValueError("Invalid answer")
        return value


class MyQuizOut(QuizOut):
    state: MyQuizStateLiteral
    attempts_used: int
    best_score: int | None
    open_attempt_id: uuid.UUID | None
    can_start: bool


class MyQuizDetail(MyQuizOut):
    attempts: list[AttemptBrief]  # newest first
