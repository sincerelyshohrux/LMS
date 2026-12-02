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

from pydantic import ValidationError
from sqlalchemy import select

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
from app.modules.access import service as access_service
from app.modules.access.models import UserType
from app.modules.access.registry import OWNER_ROLE, STUDENT_ROLE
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
    print(f"Seeded users: {created or 'nothing new'} (password: {DEMO_PASSWORD})")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("sync-permissions", help="Sync the permission registry and system roles")
    owner = sub.add_parser("create-owner", help="Create an owner account")
    owner.add_argument("--full-name", required=True)
    owner.add_argument("--username")
    owner.add_argument("--phone")
    sub.add_parser("seed", help="Create demo data (not in production)")
    sub.add_parser("generate-password", help="Print a strong human-readable password")
    args = parser.parse_args(argv)

    async def run() -> None:
        try:
            if args.command == "sync-permissions":
                await cmd_sync_permissions()
            elif args.command == "create-owner":
                await cmd_create_owner(args.full_name, args.username, args.phone)
            elif args.command == "seed":
                await cmd_seed()
            elif args.command == "generate-password":
                print(generate_password())
        finally:
            await dispose_engine()

    try:
        asyncio.run(run())
    except ValidationError as exc:
        sys.exit(f"Configuration error: {exc}")


if __name__ == "__main__":
    main()
