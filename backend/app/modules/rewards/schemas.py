import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.modules.academics.schemas import PersonBrief

CoinKindLiteral = Literal["award", "revoke", "redeem", "refund"]
CoinReasonLiteral = Literal["homework", "attendance", "activity", "quiz", "other"]
RedemptionStatusLiteral = Literal["pending", "issued", "rejected", "cancelled"]


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


class RewardSettings(BaseModel):
    enabled: bool


class AutoCoinRules(BaseModel):
    """Coins the system gives by itself; an amount of 0 switches that rule off."""

    attendance: int = Field(0, ge=0, le=100)
    homework: int = Field(0, ge=0, le=100)
    homework_percent: int = Field(80, ge=1, le=100)
    quiz: int = Field(0, ge=0, le=100)
    quiz_percent: int = Field(80, ge=1, le=100)


# --- Coins -----------------------------------------------------------------


class CoinAward(BaseModel):
    student_id: uuid.UUID
    amount: int = Field(ge=1, le=100)
    reason: CoinReasonLiteral
    note: str | None = Field(default=None, max_length=300)

    _note = field_validator("note")(_clean)


class CoinTxOut(BaseModel):
    id: uuid.UUID
    student: PersonBrief | None
    amount: int
    kind: CoinKindLiteral
    reason: CoinReasonLiteral | None
    note: str | None
    group_id: uuid.UUID | None
    created_by: PersonBrief | None
    created_at: datetime
    # For awards: whether it was taken back already.
    revoked: bool = False
    reward_title: str | None = None
    # Given by the system under the automatic rules, not by a person.
    auto: bool = False


class MemberCoins(BaseModel):
    student: PersonBrief
    balance: int
    earned_in_group: int


class GroupCoins(BaseModel):
    members: list[MemberCoins]
    recent: list[CoinTxOut]


# --- Rewards ---------------------------------------------------------------


class RewardCreate(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=1000)
    price: int = Field(ge=1, le=1_000_000)
    stock: int | None = Field(default=None, ge=0, le=100_000)
    image_id: uuid.UUID | None = None
    is_active: bool = True

    @field_validator("title", "description")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


class RewardUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    price: int | None = Field(default=None, ge=1, le=1_000_000)
    # Send "stock": null to make it unlimited; leave it out to keep it.
    stock: int | None = Field(default=None, ge=0, le=100_000)
    image_id: uuid.UUID | None = None
    is_active: bool | None = None


class RewardOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    price: int
    stock: int | None
    is_active: bool
    image_id: uuid.UUID | None
    image_url: str | None
    created_at: datetime


# --- Redemptions -----------------------------------------------------------


class RedemptionOut(BaseModel):
    id: uuid.UUID
    student: PersonBrief | None
    reward_id: uuid.UUID
    reward_title: str
    image_url: str | None
    price: int
    status: RedemptionStatusLiteral
    note: str | None
    decided_by: PersonBrief | None
    decided_at: datetime | None
    created_at: datetime
    # Staff list only: what the student has left, to judge the request.
    student_balance: int | None = None


class DecisionIn(BaseModel):
    note: str | None = Field(default=None, max_length=300)

    _note = field_validator("note")(_clean)


class RejectIn(BaseModel):
    note: str = Field(min_length=2, max_length=300)


class MyCoins(BaseModel):
    balance: int
    transactions: list[CoinTxOut]
    redemptions: list[RedemptionOut]


# --- Leaderboard -------------------------------------------------------------

LeaderPeriodLiteral = Literal["month", "all"]


class LeaderRow(BaseModel):
    rank: int
    student: PersonBrief
    earned: int
    # Hidden (None) when students look at their classmates.
    balance: int | None


class Leaderboard(BaseModel):
    period: LeaderPeriodLiteral
    group_id: uuid.UUID | None
    rows: list[LeaderRow]


class GroupBoard(BaseModel):
    group_id: uuid.UUID
    group_name: str
    course_title: str
    rows: list[LeaderRow]
    my_rank: int | None
    my_earned: int
