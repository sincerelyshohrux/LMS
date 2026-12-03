"""Quizzes with auto-grading: single choice, multiple choice and short text answers.

A quiz is edited as a draft; publishing locks its questions so every attempt is graded
against the same questions. Attempts are timed (time limit and closing time) and graded
automatically on submit or once they expire.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, CreatedAtMixin, TimestampMixin, UUIDPkMixin


class QuizStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"


class QuestionKind(StrEnum):
    SINGLE = "single"
    MULTIPLE = "multiple"
    TEXT = "text"


class Reveal(StrEnum):
    NEVER = "never"
    AFTER_CLOSE = "after_close"
    IMMEDIATELY = "immediately"


class Quiz(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "quizzes"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'published')", name="status"),
        CheckConstraint("reveal IN ('never', 'after_close', 'immediately')", name="reveal"),
        CheckConstraint("max_attempts BETWEEN 1 AND 20", name="max_attempts"),
        CheckConstraint(
            "time_limit_minutes IS NULL OR time_limit_minutes BETWEEN 1 AND 600", name="time_limit"
        ),
        CheckConstraint("opens_at IS NULL OR opens_at < closes_at", name="window"),
        Index("ix_quizzes_group_id_closes_at", "group_id", "closes_at"),
    )

    group_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    opens_at: Mapped[datetime | None]
    closes_at: Mapped[datetime]
    time_limit_minutes: Mapped[int | None] = mapped_column(SmallInteger)
    max_attempts: Mapped[int] = mapped_column(SmallInteger, default=1, server_default="1")
    shuffle_questions: Mapped[bool] = mapped_column(default=False, server_default="false")
    reveal: Mapped[str] = mapped_column(String(16), default=Reveal.AFTER_CLOSE.value)
    status: Mapped[str] = mapped_column(String(16), default=QuizStatus.DRAFT.value)
    published_at: Mapped[datetime | None]
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class QuizQuestion(UUIDPkMixin, CreatedAtMixin, Base):
    __tablename__ = "quiz_questions"
    __table_args__ = (
        UniqueConstraint("quiz_id", "position", name="uq_quiz_questions_quiz_position"),
        CheckConstraint("kind IN ('single', 'multiple', 'text')", name="kind"),
        CheckConstraint("points BETWEEN 1 AND 100", name="points"),
    )

    quiz_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("quizzes.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(SmallInteger)
    kind: Mapped[str] = mapped_column(String(16))
    prompt: Mapped[str] = mapped_column(Text)
    points: Mapped[int] = mapped_column(SmallInteger, default=1)
    # [{"id": "a1b2c3d4", "text": "...", "correct": bool}] for single/multiple choice.
    options: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    # Accepted answers for "text" questions, compared trimmed and case-insensitively.
    accepted_answers: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )


class QuizAttempt(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "quiz_attempts"
    __table_args__ = (
        UniqueConstraint(
            "quiz_id", "student_id", "attempt_no", name="uq_quiz_attempts_quiz_student_no"
        ),
        # At most one attempt in progress per student and quiz.
        Index(
            "uq_quiz_attempts_open",
            "quiz_id",
            "student_id",
            unique=True,
            postgresql_where=text("submitted_at IS NULL"),
        ),
        CheckConstraint("(submitted_at IS NULL) = (score IS NULL)", name="graded"),
    )

    quiz_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("quizzes.id", ondelete="CASCADE"), index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    attempt_no: Mapped[int] = mapped_column(SmallInteger)
    started_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    submitted_at: Mapped[datetime | None]
    # Question ids in the order shown to the student.
    question_order: Mapped[list[str]] = mapped_column(JSONB)
    # {question_id: option id | [option ids] | text}
    answers: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    score: Mapped[int | None]
    max_score: Mapped[int]
