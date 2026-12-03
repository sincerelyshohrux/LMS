import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.deps import get_principal
from app.core.pagination import PageParams, page_params
from app.core.permissions import Principal
from app.modules.notifications import service
from app.modules.notifications.schemas import NotificationOut, NotificationPage, UnreadCount

notifications_router = APIRouter(prefix="/me/notifications", tags=["notifications"])


@notifications_router.get("", response_model=NotificationPage)
async def list_notifications(
    params: PageParams = Depends(page_params),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> NotificationPage:
    return await service.list_mine(session, principal, params)


@notifications_router.get("/unread-count", response_model=UnreadCount)
async def unread_count(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> UnreadCount:
    return UnreadCount(unread=await service.unread_count(session, principal))


@notifications_router.post("/read-all", response_model=UnreadCount)
async def read_all(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> UnreadCount:
    await service.mark_all_read(session, principal)
    return UnreadCount(unread=0)


@notifications_router.post("/{notification_id}/read", response_model=NotificationOut)
async def read_one(
    notification_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session),
) -> NotificationOut:
    return await service.mark_read(session, principal, notification_id)
