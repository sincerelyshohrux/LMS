"""Excel reports: payments of a month, debtors, a group's attendance and grades.

Every report respects the caller's data scope exactly like the matching screens. Column
headers come in the caller's UI language (uz or ru). Amounts are whole so'm.
"""

import uuid
from datetime import date, datetime, time
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Principal
from app.core.xlsx import Cell, build_xlsx
from app.modules.academics.groups import get_group
from app.modules.academics.models import Group, GroupStudent, MembershipStatus
from app.modules.academics.schedule import TASHKENT
from app.modules.assignments.models import Assignment, Submission, SubmissionStatus
from app.modules.attendance.service import group_matrix
from app.modules.payments.models import Invoice, Payment
from app.modules.payments.service import _due_expr, _paid_expr, _scope, month_bounds
from app.modules.quizzes.models import Quiz, QuizAttempt, QuizStatus
from app.modules.users.models import User

Lang = Literal["uz", "ru"]

T: dict[str, dict[Lang, str]] = {
    "date": {"uz": "Sana", "ru": "Дата"},
    "student": {"uz": "O'quvchi", "ru": "Ученик"},
    "phone": {"uz": "Telefon", "ru": "Телефон"},
    "group": {"uz": "Guruh", "ru": "Группа"},
    "period": {"uz": "Oy", "ru": "Месяц"},
    "amount": {"uz": "Summa", "ru": "Сумма"},
    "method": {"uz": "Usul", "ru": "Способ"},
    "received_by": {"uz": "Qabul qildi", "ru": "Принял(а)"},
    "note": {"uz": "Izoh", "ru": "Комментарий"},
    "voided": {"uz": "Bekor qilingan", "ru": "Аннулирован"},
    "invoice": {"uz": "Hisob", "ru": "Счёт"},
    "discount": {"uz": "Chegirma", "ru": "Скидка"},
    "paid": {"uz": "To'langan", "ru": "Оплачено"},
    "debt": {"uz": "Qarz", "ru": "Долг"},
    "total": {"uz": "Jami", "ru": "Итого"},
    "present": {"uz": "Keldi", "ru": "Был"},
    "absent": {"uz": "Kelmadi", "ru": "Не был"},
    "late": {"uz": "Kechikdi", "ru": "Опоздал"},
    "excused": {"uz": "Sababli", "ru": "Уважит."},
    "percent": {"uz": "Davomat %", "ru": "Посещаемость %"},
    "quiz": {"uz": "Test", "ru": "Тест"},
    "sum": {"uz": "Jami ball", "ru": "Сумма баллов"},
    "cash": {"uz": "Naqd", "ru": "Наличные"},
    "card": {"uz": "Karta", "ru": "Карта"},
    "transfer": {"uz": "O'tkazma", "ru": "Перевод"},
    "yes": {"uz": "Ha", "ru": "Да"},
    "payments": {"uz": "To'lovlar", "ru": "Платежи"},
    "debtors": {"uz": "Qarzdorlar", "ru": "Должники"},
    "attendance": {"uz": "Davomat", "ru": "Посещаемость"},
    "grades": {"uz": "Baholar", "ru": "Оценки"},
}

MARK = {"present": "+", "absent": "-", "late": "K", "excused": "S"}


def _t(key: str, lang: Lang) -> str:
    return T[key][lang]


def _local(moment: datetime) -> str:
    return moment.astimezone(TASHKENT).strftime("%Y-%m-%d %H:%M")


def _month(period: date) -> str:
    return period.strftime("%Y-%m")


async def payments_report(
    session: AsyncSession,
    principal: Principal,
    period: date,
    branch_id: uuid.UUID | None,
    lang: Lang,
) -> tuple[str, bytes]:
    first, last = month_bounds(period)
    start = datetime.combine(first, time.min, TASHKENT)
    end = datetime.combine(last, time.max, TASHKENT)
    student = User.__table__.alias("student")
    receiver = User.__table__.alias("receiver")
    rows = (
        await session.execute(
            select(
                Payment,
                Invoice.period,
                Group.name,
                student.c.full_name,
                receiver.c.full_name,
            )
            .join(Invoice, Invoice.id == Payment.invoice_id)
            .join(Group, Group.id == Invoice.group_id)
            .join(student, student.c.id == Invoice.student_id)
            .outerjoin(receiver, receiver.c.id == Payment.received_by)
            .where(Payment.paid_at >= start, Payment.paid_at <= end, _scope(principal, branch_id))
            .order_by(Payment.paid_at, Payment.id)
        )
    ).all()
    out: list[list[Cell]] = []
    total = 0
    for pay, inv_period, group_name, student_name, receiver_name in rows:
        if pay.voided_at is None:
            total += pay.amount
        out.append(
            [
                _local(pay.paid_at),
                student_name,
                group_name,
                _month(inv_period),
                pay.amount,
                _t(pay.method, lang) if pay.method in T else pay.method,
                receiver_name or "",
                _t("yes", lang) if pay.voided_at else "",
                pay.note or "",
            ]
        )
    header = [
        _t(k, lang)
        for k in (
            "date",
            "student",
            "group",
            "period",
            "amount",
            "method",
            "received_by",
            "voided",
            "note",
        )
    ]
    name = f"{_t('payments', lang)} {_month(first)}"
    return name, build_xlsx(name, header, out, [_t("total", lang), "", "", "", total])


async def debtors_report(
    session: AsyncSession,
    principal: Principal,
    branch_id: uuid.UUID | None,
    lang: Lang,
) -> tuple[str, bytes]:
    paid, due = _paid_expr(), _due_expr()
    rows = (
        await session.execute(
            select(Invoice, paid, User.full_name, User.phone, Group.name)
            .join(Group, Group.id == Invoice.group_id)
            .join(User, User.id == Invoice.student_id)
            .where(Invoice.cancelled_at.is_(None), paid < due, _scope(principal, branch_id))
            .order_by(User.full_name, Invoice.period)
        )
    ).all()
    out: list[list[Cell]] = []
    sums = [0, 0, 0, 0]
    for inv, paid_amount, name, phone, group_name in rows:
        debt = inv.amount - inv.discount - int(paid_amount)
        values = [inv.amount, inv.discount, int(paid_amount), debt]
        sums = [a + b for a, b in zip(sums, values, strict=True)]
        out.append([name, phone or "", group_name, _month(inv.period), *values])
    header = [
        _t(k, lang)
        for k in ("student", "phone", "group", "period", "invoice", "discount", "paid", "debt")
    ]
    name = f"{_t('debtors', lang)} {datetime.now(TASHKENT).strftime('%Y-%m-%d')}"
    return name, build_xlsx(name, header, out, [_t("total", lang), "", "", "", *sums])


async def attendance_report(
    session: AsyncSession,
    principal: Principal,
    group_id: uuid.UUID,
    period: date,
    lang: Lang,
) -> tuple[str, bytes]:
    group = await get_group(session, principal, group_id)
    first, last = month_bounds(period)
    matrix = await group_matrix(session, principal, group.id, first, last)
    header = [
        _t("student", lang),
        *[d.strftime("%d.%m") for d in matrix.sessions],
        _t("present", lang),
        _t("late", lang),
        _t("absent", lang),
        _t("excused", lang),
        _t("percent", lang),
    ]
    out: list[list[Cell]] = []
    for row in matrix.students:
        c = row.counts
        out.append(
            [
                row.student.full_name,
                *[MARK.get(m, "") if m else "" for m in row.marks],
                c.present,
                c.late,
                c.absent,
                c.excused,
                round(c.percent, 1) if c.percent is not None else "",
            ]
        )
    name = f"{_t('attendance', lang)} {group.name} {_month(first)}"
    return name, build_xlsx(name, header, out)


async def grades_report(
    session: AsyncSession, principal: Principal, group_id: uuid.UUID, lang: Lang
) -> tuple[str, bytes]:
    group = await get_group(session, principal, group_id)
    assignments = list(
        await session.scalars(
            select(Assignment)
            .where(Assignment.group_id == group.id)
            .order_by(Assignment.deadline, Assignment.id)
        )
    )
    quizzes = list(
        await session.scalars(
            select(Quiz)
            .where(Quiz.group_id == group.id, Quiz.status != QuizStatus.DRAFT)
            .order_by(Quiz.closes_at, Quiz.id)
        )
    )
    students = list(
        await session.scalars(
            select(User)
            .join(GroupStudent, GroupStudent.student_id == User.id)
            .where(GroupStudent.group_id == group.id, GroupStudent.status != MembershipStatus.LEFT)
            .order_by(User.full_name)
        )
    )
    scores: dict[tuple[uuid.UUID, uuid.UUID], int] = {}
    if assignments:
        for aid, sid, score in await session.execute(
            select(Submission.assignment_id, Submission.student_id, Submission.score).where(
                Submission.assignment_id.in_([a.id for a in assignments]),
                Submission.status == SubmissionStatus.GRADED,
            )
        ):
            if score is not None:
                scores[(aid, sid)] = max(score, scores.get((aid, sid), 0))
    if quizzes:
        for qid, sid, best in await session.execute(
            select(QuizAttempt.quiz_id, QuizAttempt.student_id, func.max(QuizAttempt.score))
            .where(
                QuizAttempt.quiz_id.in_([q.id for q in quizzes]),
                QuizAttempt.submitted_at.is_not(None),
            )
            .group_by(QuizAttempt.quiz_id, QuizAttempt.student_id)
        ):
            if best is not None:
                scores[(qid, sid)] = int(best)
    quiz_max = dict(
        (
            await session.execute(
                select(QuizAttempt.quiz_id, func.max(QuizAttempt.max_score))
                .where(QuizAttempt.quiz_id.in_([q.id for q in quizzes]))
                .group_by(QuizAttempt.quiz_id)
            )
        ).all()
        if quizzes
        else []
    )
    header = [
        _t("student", lang),
        *[f"{a.title} ({a.max_score})" for a in assignments],
        *[
            f"{_t('quiz', lang)}: {q.title}" + (f" ({quiz_max[q.id]})" if q.id in quiz_max else "")
            for q in quizzes
        ],
        _t("sum", lang),
    ]
    out: list[list[Cell]] = []
    items = [a.id for a in assignments] + [q.id for q in quizzes]
    for s in students:
        values: list[Cell] = [scores.get((item, s.id)) for item in items]
        out.append([s.full_name, *values, sum(v for v in values if isinstance(v, int))])
    name = f"{_t('grades', lang)} {group.name}"
    return name, build_xlsx(name, header, out)
