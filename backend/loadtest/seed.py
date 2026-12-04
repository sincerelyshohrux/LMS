"""Bulk data for the load test: a centre of realistic size in its own database.

    python -m loadtest.seed            # run by scripts/loadtest.sh inside the api image

20 teachers, 2000 students in 100 groups, three months of attendance, invoices and payments,
homework with submissions, coins and notifications. Every load-test user has the password
LOAD_PASSWORD. Refuses to run unless the database name ends with "_load".
"""

import asyncio
import random
import sys
import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import insert, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.cli import cmd_seed
from app.core.config import get_settings
from app.core.db import dispose_engine, get_sessionmaker
from app.core.security import hash_password
from app.modules.academics.models import Course, Group, GroupStudent
from app.modules.academics.schedule import TASHKENT
from app.modules.access import service as access_service
from app.modules.access.models import UserType
from app.modules.access.registry import STUDENT_ROLE
from app.modules.assignments.models import Assignment, Submission
from app.modules.attendance.models import AttendanceMark, AttendanceSession
from app.modules.branches.models import Branch
from app.modules.notifications.models import Notification
from app.modules.payments.models import Invoice, Payment
from app.modules.rewards.models import CenterSetting, CoinTransaction
from app.modules.rewards.service import ENABLED_KEY as REWARDS_KEY
from app.modules.users.models import User

LOAD_PASSWORD = "load-pass-2026"  # noqa: S105 - throwaway load-test database only
TEACHERS = 20
GROUPS = 100
PER_GROUP = 20
DAYS = 90
ASSIGNMENTS_PER_GROUP = 8
COURSES = ["Python Backend", "Frontend React", "Ingliz tili B1", "Matematika", "Data Science"]
STATUSES = ["present"] * 7 + ["late", "absent", "excused"]
CHUNK = 5000


async def _bulk(session: AsyncSession, model: Any, rows: list[dict[str, Any]]) -> None:
    for i in range(0, len(rows), CHUNK):
        await session.execute(insert(model), rows[i : i + CHUNK])


def _months_back(today: date, n: int) -> list[date]:
    first = today.replace(day=1)
    out = []
    for _ in range(n):
        out.append(first)
        first = (first - timedelta(days=1)).replace(day=1)
    return out


async def seed() -> None:
    rng = random.Random(42)  # noqa: S311 - reproducible fake data
    now = datetime.now(UTC)
    today = now.astimezone(TASHKENT).date()
    async with get_sessionmaker()() as session:
        if await session.scalar(select(User.id).where(User.username == "lt-s0001")):
            print("load data already present")
            return
        branch = await session.scalar(select(Branch).order_by(Branch.created_at).limit(1))
        if branch is None:
            sys.exit("No branch: run the demo seed first")
        teacher_role = await access_service.get_role_by_name(session, "Teacher")
        student_role = await access_service.get_role_by_name(session, STUDENT_ROLE)
        admin_id = await session.scalar(select(User.id).where(User.username == "admin"))
        pw = hash_password(LOAD_PASSWORD)  # one hash for everyone: hashing 2000 is slow

        teachers: list[dict[str, Any]] = [
            {
                "id": uuid.uuid4(),
                "role_id": teacher_role.id,
                "user_type": UserType.STAFF,
                "branch_id": branch.id,
                "full_name": f"O'qituvchi {i:02d}",
                "username": f"lt-t{i:02d}",
                "password_hash": pw,
            }
            for i in range(1, TEACHERS + 1)
        ]
        students: list[dict[str, Any]] = [
            {
                "id": uuid.uuid4(),
                "role_id": student_role.id,
                "user_type": UserType.STUDENT,
                "branch_id": branch.id,
                "full_name": f"O'quvchi {i:04d}",
                "username": f"lt-s{i:04d}",
                "phone": f"+99890{i:07d}",
                "password_hash": pw,
                "can_change_password": False,
            }
            for i in range(1, GROUPS * PER_GROUP + 1)
        ]
        await _bulk(session, User, teachers + students)

        courses: list[dict[str, Any]] = [
            {"id": uuid.uuid4(), "title": f"{t} (load)", "duration_months": 6} for t in COURSES
        ]
        await _bulk(session, Course, courses)
        schedule_a = [
            {"weekday": d, "start_time": "14:00", "duration_minutes": 90} for d in (1, 3, 5)
        ]
        schedule_b = [
            {"weekday": d, "start_time": "16:00", "duration_minutes": 90} for d in (2, 4, 6)
        ]
        groups: list[dict[str, Any]] = [
            {
                "id": uuid.uuid4(),
                "name": f"LT-{g:03d}",
                "course_id": courses[g % len(courses)]["id"],
                "teacher_id": teachers[g % TEACHERS]["id"],
                "branch_id": branch.id,
                "schedule": schedule_a if g % 2 else schedule_b,
                "start_date": today - timedelta(days=DAYS),
                "status": "active",
                "monthly_fee": 500_000,
            }
            for g in range(GROUPS)
        ]
        await _bulk(session, Group, groups)
        members: dict[uuid.UUID, list[uuid.UUID]] = {}
        rows: list[dict[str, Any]] = []
        for g, group in enumerate(groups):
            ids = [s["id"] for s in students[g * PER_GROUP : (g + 1) * PER_GROUP]]
            members[group["id"]] = ids
            rows += [{"group_id": group["id"], "student_id": sid} for sid in ids]
        await _bulk(session, GroupStudent, rows)

        sessions: list[dict[str, Any]] = []
        marks: list[dict[str, Any]] = []
        for group in groups:
            weekdays = {s["weekday"] for s in group["schedule"]}
            for i in range(DAYS):
                day = group["start_date"] + timedelta(days=i)
                if day >= today or day.isoweekday() not in weekdays:
                    continue
                sid = uuid.uuid4()
                sessions.append(
                    {
                        "id": sid,
                        "group_id": group["id"],
                        "session_date": day,
                        "created_by": group["teacher_id"],
                        "created_at": datetime.combine(day, time(15), TASHKENT),
                    }
                )
                marks += [
                    {
                        "session_id": sid,
                        "student_id": st,
                        "status": rng.choice(STATUSES),
                        "marked_by": group["teacher_id"],
                    }
                    for st in members[group["id"]]
                ]
        await _bulk(session, AttendanceSession, sessions)
        await _bulk(session, AttendanceMark, marks)

        invoices: list[dict[str, Any]] = []
        payments: list[dict[str, Any]] = []
        for group in groups:
            for period in _months_back(today, 3):
                for st in members[group["id"]]:
                    iid = uuid.uuid4()
                    invoices.append(
                        {
                            "id": iid,
                            "student_id": st,
                            "group_id": group["id"],
                            "period": period,
                            "amount": 500_000,
                            "created_by": admin_id,
                        }
                    )
                    paid = rng.random()
                    if paid < 0.85:
                        payments.append(
                            {
                                "invoice_id": iid,
                                "amount": 500_000 if paid < 0.7 else 250_000,
                                "method": rng.choice(["cash", "card", "transfer"]),
                                "paid_at": datetime.combine(
                                    period + timedelta(days=5), time(11), TASHKENT
                                ),
                                "received_by": admin_id,
                            }
                        )
        await _bulk(session, Invoice, invoices)
        await _bulk(session, Payment, payments)

        assignments: list[dict[str, Any]] = []
        submissions: list[dict[str, Any]] = []
        for group in groups:
            for a in range(ASSIGNMENTS_PER_GROUP):
                aid = uuid.uuid4()
                deadline = now - timedelta(days=7 * (ASSIGNMENTS_PER_GROUP - a) - 10)
                assignments.append(
                    {
                        "id": aid,
                        "group_id": group["id"],
                        "title": f"Vazifa {a + 1}",
                        "description": "Load test",
                        "deadline": deadline,
                        "max_score": 10,
                        "submission_type": "text",
                        "created_by": group["teacher_id"],
                    }
                )
                for st in members[group["id"]]:
                    if rng.random() > 0.8:
                        continue
                    graded = rng.random() < 0.7
                    submissions.append(
                        {
                            "assignment_id": aid,
                            "student_id": st,
                            "version": 1,
                            "text": "Javob",
                            "submitted_at": deadline - timedelta(hours=5),
                            "is_late": False,
                            "status": "graded" if graded else "submitted",
                            "score": rng.randint(4, 10) if graded else None,
                            "graded_by": group["teacher_id"] if graded else None,
                            "graded_at": deadline + timedelta(days=1) if graded else None,
                        }
                    )
        await _bulk(session, Assignment, assignments)
        await _bulk(session, Submission, submissions)

        coins: list[dict[str, Any]] = []
        notes: list[dict[str, Any]] = []
        for group in groups:
            for st in members[group["id"]]:
                coins += [
                    {
                        "student_id": st,
                        "amount": rng.randint(1, 10),
                        "kind": "award",
                        "reason": rng.choice(["homework", "attendance", "activity"]),
                        "group_id": group["id"],
                        "created_by": group["teacher_id"],
                        "created_at": now - timedelta(days=rng.randint(0, DAYS)),
                    }
                    for _ in range(5)
                ]
                notes += [
                    {
                        "user_id": st,
                        "kind": "coins.awarded",
                        "data": {"amount": 5},
                        "created_at": now - timedelta(days=rng.randint(0, 30)),
                        "read_at": now if rng.random() < 0.6 else None,
                    }
                    for _ in range(10)
                ]
        await _bulk(session, CoinTransaction, coins)
        await _bulk(session, Notification, notes)
        await session.execute(
            pg_insert(CenterSetting)
            .values(key=REWARDS_KEY, value=True)
            .on_conflict_do_nothing(index_elements=[CenterSetting.key])
        )
        await session.commit()
        # Fresh planner statistics, as autovacuum would gather on a live database.
        await session.execute(text("ANALYZE"))
        await session.commit()
    print(
        f"load data: {len(teachers)} teachers, {len(students)} students, {len(groups)} groups, "
        f"{len(marks)} attendance marks, {len(invoices)} invoices, {len(payments)} payments, "
        f"{len(submissions)} submissions, {len(coins)} coins, {len(notes)} notifications"
    )


async def main() -> None:
    if not get_settings().database_url.rsplit("/", 1)[-1].endswith("_load"):
        sys.exit("Refusing: the load test seeds only a database whose name ends with _load")
    try:
        await cmd_seed()
        await seed()
    finally:
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
