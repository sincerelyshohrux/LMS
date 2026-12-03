"""Test fixtures. Tests run against real PostgreSQL and Redis started with testcontainers."""

import os
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from testcontainers.core.container import DockerContainer
from testcontainers.postgres import PostgresContainer
from testcontainers.redis import RedisContainer

os.environ.update(
    {
        "ENV": "test",
        "JWT_SECRET": "test-secret-test-secret-test-secret-0123",
        "REFRESH_COOKIE_SECURE": "false",
        "LOGIN_RATE_PER_IP_PER_MINUTE": "1000",
        "LOGIN_RATE_PER_IDENTIFIER_PER_MINUTE": "1000",
    }
)

from alembic.config import Config

from alembic import command
from app.core.config import get_settings
from app.core.db import dispose_engine, get_sessionmaker
from app.core.redis import close_redis, get_redis
from app.core.security import hash_password
from app.modules.access.models import UserType
from app.modules.access.service import get_role_by_name, sync_registry
from app.modules.branches.models import Branch
from app.modules.media.storage import get_storage
from app.modules.users.models import User

BACKEND_DIR = Path(__file__).resolve().parent.parent
PASSWORD = "Strong-pass-123"


@pytest.fixture(scope="session", autouse=True)
def _infrastructure() -> Iterator[None]:
    with (
        PostgresContainer("postgres:16-alpine", driver="asyncpg") as pg,
        RedisContainer("redis:7-alpine") as redis,
        DockerContainer("rustfs/rustfs:1.0.7")
        .with_env("RUSTFS_ACCESS_KEY", "test-access")
        .with_env("RUSTFS_SECRET_KEY", "test-secret-key")
        .with_exposed_ports(9000) as storage,
    ):
        os.environ["DATABASE_URL"] = pg.get_connection_url()
        host = redis.get_container_host_ip()
        os.environ["REDIS_URL"] = f"redis://{host}:{redis.get_exposed_port(6379)}/0"
        s3_url = f"http://{storage.get_container_host_ip()}:{storage.get_exposed_port(9000)}"
        os.environ.update(
            {
                "S3_ENDPOINT_URL": s3_url,
                "S3_PUBLIC_ENDPOINT_URL": s3_url,
                "S3_ACCESS_KEY": "test-access",
                "S3_SECRET_KEY": "test-secret-key",
                "S3_BUCKET": "test-media",
            }
        )
        get_settings.cache_clear()
        get_storage.cache_clear()
        _wait_for_storage()

        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.attributes["configure_logger"] = False
        command.upgrade(cfg, "head")
        yield


def _wait_for_storage() -> None:
    import asyncio
    import time

    from botocore.exceptions import BotoCoreError, ClientError

    deadline = time.monotonic() + 60
    while True:
        try:
            asyncio.run(get_storage().ensure_bucket(["http://localhost:5173"]))
            return
        except (BotoCoreError, ClientError):
            if time.monotonic() > deadline:
                raise
            time.sleep(1)


@pytest.fixture(autouse=True)
async def _clean_state() -> AsyncIterator[None]:
    async with get_sessionmaker()() as session:
        tables = ", ".join(
            [
                "notifications",
                "coin_transactions",
                "reward_redemptions",
                "rewards",
                "center_settings",
                "submission_files",
                "submissions",
                "quiz_attempts",
                "quiz_questions",
                "quizzes",
                "payments",
                "invoices",
                "attendance_marks",
                "attendance_sessions",
                "assignment_attachments",
                "assignments",
                "lesson_materials",
                "media_files",
                "lesson_progress",
                "lesson_releases",
                "group_students",
                "groups",
                "lessons",
                "course_modules",
                "courses",
                "audit_logs",
                "login_history",
                "refresh_tokens",
                "user_permissions",
                "users",
                "role_permissions",
                "roles",
                "permissions",
                "branches",
            ]
        )
        await session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
        await session.commit()
        await sync_registry(session)
    await get_redis().flushdb()
    yield
    # Engine and Redis client are bound to this test's event loop.
    await dispose_engine()
    await close_redis()


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    from app.main import create_app

    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def _create_branch(name: str) -> uuid.UUID:
    async with get_sessionmaker()() as session:
        branch = Branch(name=name)
        session.add(branch)
        await session.commit()
        return branch.id


@pytest.fixture
async def branch() -> uuid.UUID:
    return await _create_branch("Chilonzor")


@pytest.fixture
async def other_branch() -> uuid.UUID:
    return await _create_branch("Yunusobod")


MakeUser = Callable[..., Awaitable[User]]


@pytest.fixture
def make_user() -> MakeUser:
    async def factory(
        username: str,
        *,
        role: str,
        user_type: UserType,
        branch_id: uuid.UUID | None,
        password: str = PASSWORD,
        must_change_password: bool = False,
        phone: str | None = None,
    ) -> User:
        async with get_sessionmaker()() as session:
            role_obj = await get_role_by_name(session, role)
            user = User(
                username=username,
                phone=phone,
                full_name=username.title(),
                role_id=role_obj.id,
                user_type=user_type,
                branch_id=branch_id,
                password_hash=hash_password(password),
                must_change_password=must_change_password,
                can_change_password=user_type != UserType.STUDENT,
            )
            session.add(user)
            await session.commit()
            return await session.scalar(select(User).where(User.id == user.id))  # type: ignore[return-value]

    return factory


async def login(client: AsyncClient, identifier: str, password: str = PASSWORD) -> str:
    response = await client.post(
        "/api/v1/auth/login", json={"identifier": identifier, "password": password}
    )
    assert response.status_code == 200, response.text
    token: str = response.json()["access_token"]
    return token


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@dataclass
class Actors:
    owner: str
    admin: str
    teacher: str
    owner_user: User
    admin_user: User
    teacher_user: User


@pytest.fixture
async def actors(client: AsyncClient, make_user: MakeUser, branch: uuid.UUID) -> Actors:
    """Owner, an Administrator and a Teacher of `branch`, already logged in."""
    owner = await make_user("owner", role="Owner", user_type=UserType.OWNER, branch_id=None)
    admin = await make_user(
        "admin", role="Administrator", user_type=UserType.STAFF, branch_id=branch
    )
    teacher = await make_user("teacher", role="Teacher", user_type=UserType.STAFF, branch_id=branch)
    return Actors(
        owner=await login(client, "owner"),
        admin=await login(client, "admin"),
        teacher=await login(client, "teacher"),
        owner_user=owner,
        admin_user=admin,
        teacher_user=teacher,
    )
