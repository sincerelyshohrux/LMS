import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.modules.academics.schemas import PersonBrief

PaymentMethodLiteral = Literal["cash", "card", "transfer"]
InvoiceStatusLiteral = Literal["unpaid", "partial", "paid", "cancelled"]

MAX_AMOUNT = 100_000_000


def _first_of_month(value: dt.date) -> dt.date:
    return value.replace(day=1)


def _reason(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("A reason is required")
    return value


class GenerateIn(BaseModel):
    """Issue invoices for one month. Any day of the month may be given."""

    period: dt.date
    group_id: uuid.UUID | None = None

    @field_validator("period")
    @classmethod
    def _month(cls, value: dt.date) -> dt.date:
        return _first_of_month(value)


class GenerateOut(BaseModel):
    period: dt.date
    created: int
    skipped: int  # already invoiced


class InvoiceCreate(BaseModel):
    student_id: uuid.UUID
    group_id: uuid.UUID
    period: dt.date
    amount: int | None = Field(default=None, ge=0, le=MAX_AMOUNT)  # default: the group's fee
    discount: int = Field(default=0, ge=0, le=MAX_AMOUNT)
    note: str | None = Field(default=None, max_length=500)

    @field_validator("period")
    @classmethod
    def _month(cls, value: dt.date) -> dt.date:
        return _first_of_month(value)


class InvoiceUpdate(BaseModel):
    discount: int | None = Field(default=None, ge=0, le=MAX_AMOUNT)
    note: str | None = Field(default=None, max_length=500)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        return _reason(value)


class PaymentCreate(BaseModel):
    amount: int = Field(gt=0, le=MAX_AMOUNT)
    method: PaymentMethodLiteral
    note: str | None = Field(default=None, max_length=1000)


class PaymentOut(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    amount: int
    method: PaymentMethodLiteral
    paid_at: dt.datetime
    received_by: PersonBrief | None
    note: str | None
    voided_at: dt.datetime | None
    voided_by: PersonBrief | None
    void_reason: str | None


class GroupRef(BaseModel):
    id: uuid.UUID
    name: str


class InvoiceOut(BaseModel):
    id: uuid.UUID
    student: PersonBrief
    group: GroupRef
    period: dt.date
    amount: int
    discount: int
    due: int  # amount - discount (0 when cancelled)
    paid: int  # sum of payments that are not voided
    remaining: int
    status: InvoiceStatusLiteral
    note: str | None
    created_at: dt.datetime
    cancelled_at: dt.datetime | None
    cancel_reason: str | None


class InvoiceDetail(InvoiceOut):
    payments: list[PaymentOut]  # newest first, voided included


class InvoiceSummary(BaseModel):
    period: dt.date | None
    invoices: int
    due: int
    paid: int
    outstanding: int
    unpaid: int
    partial: int
    fully_paid: int


class MyBilling(BaseModel):
    outstanding: int
    invoices: list[InvoiceDetail]  # newest period first, cancelled hidden


class ReminderSettings(BaseModel):
    """Monthly "please pay" reminders to students who owe money."""

    enabled: bool = False
    # Day of the month from which this month's invoices are reminded about.
    day: int = Field(5, ge=1, le=28)
    # Remind again after this many days while the debt stays; 0 = only once.
    repeat_days: int = Field(7, ge=0, le=31)


class RemindOut(BaseModel):
    students: int


class Debtor(BaseModel):
    student: PersonBrief
    debt: int
    months: int


class DebtorsSummary(BaseModel):
    total_debt: int
    debtors: int
    top: list[Debtor]
