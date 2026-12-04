from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import dispose_engine, get_sessionmaker
from app.core.errors import register_error_handlers
from app.core.http_security import BodySizeLimitMiddleware, SecurityHeadersMiddleware
from app.core.logging import RequestContextMiddleware, configure_logging
from app.core.redis import close_redis, get_redis
from app.modules.academics.router import cabinet_router, courses_router, groups_router
from app.modules.access.router import router as access_router
from app.modules.assignments.router import assignments_router
from app.modules.attendance.router import attendance_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.branches.router import router as branches_router
from app.modules.certificates.router import certificates_router
from app.modules.leads.router import leads_router
from app.modules.media.router import media_router
from app.modules.monitoring.router import monitoring_router
from app.modules.notifications.router import notifications_router
from app.modules.payments.router import payments_router
from app.modules.progress.router import progress_router
from app.modules.quizzes.router import quizzes_router
from app.modules.reports.router import reports_router
from app.modules.rewards.router import rewards_router
from app.modules.schedule.router import schedule_router
from app.modules.users.router import staff_router, students_router

API_PREFIX = "/api/v1"

OPENAPI_TAGS = [
    {"name": "auth", "description": "Login, tokens, password change"},
    {"name": "staff", "description": "Staff accounts"},
    {"name": "students", "description": "Student accounts"},
    {"name": "access", "description": "Permissions, roles and per-user overrides"},
    {"name": "branches", "description": "Branches"},
    {"name": "courses", "description": "Courses, modules and lessons (global)"},
    {"name": "groups", "description": "Groups, membership, lesson releases and progress"},
    {"name": "cabinet", "description": "Student cabinet: own groups and released lessons"},
    {"name": "assignments", "description": "Assignments, versioned submissions and grading"},
    {"name": "media", "description": "Direct-to-storage uploads, signed downloads, lesson media"},
    {"name": "audit", "description": "Audit log and login history (read-only)"},
    {"name": "system", "description": "Health checks"},
]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await dispose_engine()
    await close_redis()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        openapi_tags=OPENAPI_TAGS,
        lifespan=lifespan,
        docs_url=None if settings.env == "production" else "/docs",
        redoc_url=None,
        openapi_url=None if settings.env == "production" else "/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,  # needed for the refresh-token cookie
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware)
    register_error_handlers(app)

    api = APIRouter(prefix=API_PREFIX)
    for router in (
        auth_router,
        staff_router,
        students_router,
        access_router,
        branches_router,
        courses_router,
        groups_router,
        cabinet_router,
        media_router,
        assignments_router,
        attendance_router,
        payments_router,
        quizzes_router,
        rewards_router,
        notifications_router,
        schedule_router,
        reports_router,
        progress_router,
        leads_router,
        certificates_router,
        monitoring_router,
        audit_router,
    ):
        api.include_router(router)

    @api.get("/health", tags=["system"])
    async def health() -> dict[str, Any]:
        async with get_sessionmaker()() as session:
            await session.execute(text("SELECT 1"))
        await get_redis().ping()
        return {"status": "ok"}

    app.include_router(api)
    return app


app = create_app()
