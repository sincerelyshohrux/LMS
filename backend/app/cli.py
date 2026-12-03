"""Management commands.

python -m app.cli sync-permissions
python -m app.cli create-owner --full-name "Ali Valiyev" --username ali
python -m app.cli seed           # demo data, refuses to run in production
"""

import argparse
import asyncio
import getpass
import os
import sys
from datetime import UTC, date, datetime, time, timedelta

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import dispose_engine, get_sessionmaker
from app.core.errors import AppError
from app.core.security import (
    USERNAME_RE,
    generate_password,
    hash_password,
    normalize_phone,
    validate_password_policy,
)
from app.modules.academics.models import (
    Course,
    CourseModule,
    Group,
    GroupStatus,
    GroupStudent,
    Lesson,
    LessonRelease,
)
from app.modules.access import service as access_service
from app.modules.access.models import UserType
from app.modules.access.registry import OWNER_ROLE, STUDENT_ROLE
from app.modules.assignments.models import Assignment
from app.modules.branches.models import Branch
from app.modules.users.models import User


async def cmd_sync_permissions() -> None:
    async with get_sessionmaker()() as session:
        result = await access_service.sync_registry(session)
    print(
        f"Permissions synced. added={len(result.added)} removed={len(result.removed)} "
        f"roles_created={result.roles_created}"
    )


def _read_password() -> str:
    # Never accept the password as a CLI argument: it would end up in shell history.
    env_password = os.environ.get("LMS_OWNER_PASSWORD")
    if env_password:
        return env_password
    first = getpass.getpass("Owner password: ")
    if first != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match")
    return first


async def cmd_create_owner(full_name: str, username: str | None, phone: str | None) -> None:
    username = username.lower() if username else None
    if username and not USERNAME_RE.match(username):
        sys.exit("Invalid username (3-32 chars: a-z, 0-9, '.', '_', starting with a letter)")
    normalized_phone = normalize_phone(phone) if phone else None
    if phone and normalized_phone is None:
        sys.exit("Invalid phone, expected +998XXXXXXXXX")
    if not username and not normalized_phone:
        sys.exit("Provide --username or --phone")

    password = _read_password()
    try:
        validate_password_policy(password, username=username, phone=normalized_phone)
    except AppError as exc:
        sys.exit(f"Weak password: {exc.details.get('problems')}")

    async with get_sessionmaker()() as session:
        await access_service.sync_registry(session)
        role = await access_service.get_role_by_name(session, OWNER_ROLE)
        clash = await session.scalar(
            select(User.id).where(
                (User.username == username) if username else (User.phone == normalized_phone)
            )
        )
        if clash:
            sys.exit("A user with this username/phone already exists")
        session.add(
            User(
                role_id=role.id,
                user_type=UserType.OWNER,
                branch_id=None,
                full_name=full_name,
                username=username,
                phone=normalized_phone,
                password_hash=hash_password(password),
                # The owner chose this password themselves.
                must_change_password=False,
                can_change_password=True,
            )
        )
        await session.commit()
    print(f"Owner created: {username or normalized_phone}")


DEMO_PASSWORD = "demo-pass-2026"  # noqa: S105 - local demo data only


async def cmd_seed() -> None:
    if get_settings().env == "production":
        sys.exit("Refusing to seed demo data in production")
    async with get_sessionmaker()() as session:
        await access_service.sync_registry(session)
        branch = await session.scalar(select(Branch).order_by(Branch.created_at).limit(1))
        if branch is None:
            branch = Branch(name="Asosiy filial")
            session.add(branch)
            await session.flush()

        demo = [
            ("Demo Owner", "owner", OWNER_ROLE, UserType.OWNER),
            ("Demo Administrator", "admin", "Administrator", UserType.STAFF),
            ("Demo Teacher", "teacher", "Teacher", UserType.STAFF),
            ("Demo Student", "student", STUDENT_ROLE, UserType.STUDENT),
        ]
        created = []
        for full_name, username, role_name, user_type in demo:
            if await session.scalar(select(User.id).where(User.username == username)):
                continue
            role = await access_service.get_role_by_name(session, role_name)
            session.add(
                User(
                    role_id=role.id,
                    user_type=user_type,
                    branch_id=None if user_type == UserType.OWNER else branch.id,
                    full_name=full_name,
                    username=username,
                    password_hash=hash_password(DEMO_PASSWORD),
                    must_change_password=False,
                    can_change_password=user_type != UserType.STUDENT,
                )
            )
            created.append(username)
        await session.commit()
        academics = await _seed_academics(session, branch)
        assignments = await _seed_assignments(session)
        attendance = await _seed_attendance(session)
        billing = await _seed_billing(session)
        quizzes = await _seed_quiz(session)
    print(f"Seeded users: {created or 'nothing new'} (password: {DEMO_PASSWORD})")
    print(f"Seeded academics: {academics}")
    print(f"Seeded assignments: {assignments}")
    print(f"Seeded attendance: {attendance}")
    print(f"Seeded billing: {billing}")
    print(f"Seeded quizzes: {quizzes}")


_DEMO_COURSE = {
    "Python asoslari": ["O'zgaruvchilar va turlar", "Shartlar va sikllar", "Funksiyalar"],
    "Web backend": ["HTTP va REST", "FastAPI bilan birinchi API", "Ma'lumotlar bazasi"],
}


async def _seed_academics(session: AsyncSession, branch: Branch) -> str:
    """A course with lessons and one active group taught by the demo teacher."""
    if await session.scalar(select(Course.id).where(Course.title == "Python Backend")):
        return "nothing new"
    teacher = await session.scalar(select(User).where(User.username == "teacher"))
    student = await session.scalar(select(User).where(User.username == "student"))
    if teacher is None or student is None:
        return "skipped (demo users missing)"

    course = Course(
        title="Python Backend", description="Noldan backend dasturchigacha", duration_months=6
    )
    session.add(course)
    await session.flush()
    lessons: list[Lesson] = []
    for m_pos, (module_title, titles) in enumerate(_DEMO_COURSE.items(), start=1):
        module = CourseModule(course_id=course.id, title=module_title, position=m_pos)
        session.add(module)
        await session.flush()
        for l_pos, title in enumerate(titles, start=1):
            lesson = Lesson(
                module_id=module.id,
                title=title,
                position=l_pos,
                content=f"# {title}\n\nDars matni shu yerda bo'ladi.",
            )
            session.add(lesson)
            lessons.append(lesson)
    await session.flush()

    group = Group(
        name="PY-1",
        course_id=course.id,
        teacher_id=teacher.id,
        branch_id=branch.id,
        schedule=[
            {"weekday": 1, "start_time": "14:00", "duration_minutes": 90},
            {"weekday": 3, "start_time": "14:00", "duration_minutes": 90},
            {"weekday": 5, "start_time": "14:00", "duration_minutes": 90},
        ],
        start_date=date.today() - timedelta(days=14),
        status=GroupStatus.ACTIVE.value,
    )
    session.add(group)
    await session.flush()
    session.add(GroupStudent(group_id=group.id, student_id=student.id))
    for lesson in lessons[:2]:
        session.add(LessonRelease(group_id=group.id, lesson_id=lesson.id, released_by=teacher.id))
    await session.commit()
    return f"course 'Python Backend' ({len(lessons)} lessons), group PY-1"


async def _seed_assignments(session: AsyncSession) -> str:
    """Two assignments for the demo group: a text answer and a link, one week apart."""
    group = await session.scalar(select(Group).where(Group.name == "PY-1"))
    teacher = await session.scalar(select(User).where(User.username == "teacher"))
    if group is None or teacher is None:
        return "skipped (demo group missing)"
    if await session.scalar(select(Assignment.id).where(Assignment.group_id == group.id)):
        return "nothing new"
    now = datetime.now(UTC)
    session.add_all(
        [
            Assignment(
                group_id=group.id,
                title="O'zgaruvchilar: 5 ta misol",
                description="Har xil turdagi 5 ta o'zgaruvchi yarating va izoh yozing.",
                deadline=now + timedelta(days=3),
                max_score=10,
                submission_type="text",
                created_by=teacher.id,
            ),
            Assignment(
                group_id=group.id,
                title="Sikllar: GitHub repozitoriy",
                description="FizzBuzz masalasini yechib, repozitoriy havolasini yuboring.",
                deadline=now + timedelta(days=10),
                max_score=20,
                submission_type="link",
                allow_late=True,
                created_by=teacher.id,
            ),
        ]
    )
    await session.commit()
    return "2 assignments for PY-1"


async def _seed_attendance(session: AsyncSession) -> str:
    """Marks for the scheduled PY-1 days of the last two weeks (before today)."""
    from app.modules.academics.schedule import TASHKENT
    from app.modules.attendance.models import AttendanceMark, AttendanceSession
    from app.modules.attendance.service import today_tashkent

    group = await session.scalar(select(Group).where(Group.name == "PY-1"))
    teacher = await session.scalar(select(User).where(User.username == "teacher"))
    student = await session.scalar(select(User).where(User.username == "student"))
    if group is None or teacher is None or student is None:
        return "skipped (demo group missing)"
    if await session.scalar(
        select(AttendanceSession.id).where(AttendanceSession.group_id == group.id)
    ):
        return "nothing new"
    weekdays = {int(slot["weekday"]) for slot in group.schedule}
    today = today_tashkent()
    days = [
        d
        for d in (group.start_date + timedelta(days=i) for i in range(30))
        if d < today and d.isoweekday() in weekdays
    ]
    pattern = ["present", "present", "late", "present", "absent", "excused"]
    for i, day in enumerate(days):
        # Taken during the lesson, except every fourth day (late, for the on-time KPI).
        taken = day if i % 4 else day + timedelta(days=1)
        att = AttendanceSession(
            group_id=group.id,
            session_date=day,
            created_by=teacher.id,
            created_at=datetime.combine(taken, time(15, 0), TASHKENT),
        )
        session.add(att)
        await session.flush()
        session.add(
            AttendanceMark(
                session_id=att.id,
                student_id=student.id,
                status=pattern[i % len(pattern)],
                marked_by=teacher.id,
            )
        )
    await session.commit()
    return f"{len(days)} sessions for PY-1"


async def _seed_billing(session: AsyncSession) -> str:
    """A monthly fee for PY-1, this month's invoices and a partial cash payment."""
    from app.modules.payments.models import Invoice, Payment
    from app.modules.payments.service import current_period, issue_month

    group = await session.scalar(select(Group).where(Group.name == "PY-1"))
    admin = await session.scalar(select(User).where(User.username == "admin"))
    if group is None:
        return "skipped (demo group missing)"
    if await session.scalar(select(Invoice.id).where(Invoice.group_id == group.id)):
        return "nothing new"
    group.monthly_fee = 600_000
    await session.commit()
    created, _ = await issue_month(session, current_period(), None, Group.id == group.id)
    invoice = await session.scalar(select(Invoice).where(Invoice.group_id == group.id))
    if invoice is not None:
        session.add(
            Payment(
                invoice_id=invoice.id,
                amount=250_000,
                method="cash",
                paid_at=datetime.now(UTC),
                received_by=admin.id if admin else None,
            )
        )
        await session.commit()
    return f"fee 600 000 so'm for PY-1, {created} invoice(s), one partial payment"


async def _seed_quiz(session: AsyncSession) -> str:
    """A published three-question quiz for PY-1, open for a week."""
    from app.modules.quizzes.models import Quiz, QuizQuestion

    group = await session.scalar(select(Group).where(Group.name == "PY-1"))
    teacher = await session.scalar(select(User).where(User.username == "teacher"))
    if group is None or teacher is None:
        return "skipped (demo group missing)"
    if await session.scalar(select(Quiz.id).where(Quiz.group_id == group.id)):
        return "nothing new"
    now = datetime.now(UTC)
    quiz = Quiz(
        group_id=group.id,
        title="Python asoslari: 1-test",
        description="O'zgaruvchilar va turlar bo'yicha qisqa test.",
        closes_at=now + timedelta(days=7),
        time_limit_minutes=15,
        max_attempts=2,
        reveal="immediately",
        status="published",
        published_at=now,
        created_by=teacher.id,
    )
    session.add(quiz)
    await session.flush()
    session.add_all(
        [
            QuizQuestion(
                quiz_id=quiz.id,
                position=1,
                kind="single",
                prompt="`type(3.0)` nima qaytaradi?",
                points=1,
                options=[
                    {"id": "a1", "text": "int", "correct": False},
                    {"id": "a2", "text": "float", "correct": True},
                    {"id": "a3", "text": "str", "correct": False},
                ],
            ),
            QuizQuestion(
                quiz_id=quiz.id,
                position=2,
                kind="multiple",
                prompt="Qaysilari o'zgarmas (immutable) turlar?",
                points=2,
                options=[
                    {"id": "b1", "text": "tuple", "correct": True},
                    {"id": "b2", "text": "list", "correct": False},
                    {"id": "b3", "text": "str", "correct": True},
                    {"id": "b4", "text": "dict", "correct": False},
                ],
            ),
            QuizQuestion(
                quiz_id=quiz.id,
                position=3,
                kind="text",
                prompt="Ekranga chiqarish funksiyasining nomi?",
                points=1,
                accepted_answers=["print", "print()"],
            ),
        ]
    )
    await session.commit()
    return "1 quiz for PY-1"


async def cmd_init_storage() -> None:
    from app.modules.media.storage import get_storage

    settings = get_settings()
    await get_storage().ensure_bucket(settings.cors_origins)
    print(f"Bucket '{settings.s3_bucket}' ready (CORS: {', '.join(settings.cors_origins)})")


async def cmd_audit_partitions() -> None:
    from app.modules.audit.partitions import apply_retention, ensure_partitions

    async with get_sessionmaker()() as session:
        created = await ensure_partitions(session)
        dropped = await apply_retention(session)
    print(f"Created partitions: {', '.join(created) or 'none'}")
    print(f"Dropped by retention: {', '.join(dropped) or 'none'}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("sync-permissions", help="Sync the permission registry and system roles")
    owner = sub.add_parser("create-owner", help="Create an owner account")
    owner.add_argument("--full-name", required=True)
    owner.add_argument("--username")
    owner.add_argument("--phone")
    sub.add_parser("seed", help="Create demo data (not in production)")
    sub.add_parser("init-storage", help="Create the media bucket and its CORS rules")
    sub.add_parser("generate-password", help="Print a strong human-readable password")
    sub.add_parser("audit-partitions", help="Create upcoming audit partitions, apply retention")
    args = parser.parse_args(argv)

    async def run() -> None:
        try:
            if args.command == "sync-permissions":
                await cmd_sync_permissions()
            elif args.command == "create-owner":
                await cmd_create_owner(args.full_name, args.username, args.phone)
            elif args.command == "seed":
                await cmd_seed()
            elif args.command == "init-storage":
                await cmd_init_storage()
            elif args.command == "generate-password":
                print(generate_password())
            elif args.command == "audit-partitions":
                await cmd_audit_partitions()
        finally:
            await dispose_engine()

    try:
        asyncio.run(run())
    except ValidationError as exc:
        sys.exit(f"Configuration error: {exc}")


if __name__ == "__main__":
    main()
