from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_session
from app.core.deps import get_current_user, get_principal, get_user_for_password_change
from app.core.http_security import ip_rate_limit, require_trusted_origin
from app.core.permissions import Principal
from app.modules.auth import service
from app.modules.auth.schemas import ChangePasswordIn, LoginIn, MeOut, TokenOut
from app.modules.users.models import User

router = APIRouter(prefix="/auth", tags=["auth"])

_ORIGIN_CHECK = [Depends(require_trusted_origin)]

_COOKIE_PATH = "/api/v1/auth"


def _set_refresh_cookie(response: Response, tokens: service.IssuedTokens) -> None:
    settings = get_settings()
    if tokens.refresh_token is None or tokens.refresh_expires_at is None:
        return
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=tokens.refresh_token,
        expires=tokens.refresh_expires_at,
        path=_COOKIE_PATH,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite="strict",
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path=_COOKIE_PATH,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite="strict",
    )


def _token_out(tokens: service.IssuedTokens) -> TokenOut:
    return TokenOut(
        access_token=tokens.access_token,
        expires_in=tokens.access_expires_in,
        scope="full" if tokens.scope == "full" else "password_change",
    )


def _refresh_cookie(request: Request) -> str | None:
    return request.cookies.get(get_settings().refresh_cookie_name)


@router.post("/login", response_model=TokenOut, dependencies=_ORIGIN_CHECK)
async def login(
    data: LoginIn, response: Response, session: AsyncSession = Depends(get_session)
) -> TokenOut:
    """Returns a full session, or a limited `password_change` token if the password must be
    changed first. The refresh token is set as an httpOnly cookie."""
    tokens = await service.login(session, data.identifier, data.password)
    _set_refresh_cookie(response, tokens)
    return _token_out(tokens)


@router.post(
    "/refresh",
    response_model=TokenOut,
    dependencies=[
        *_ORIGIN_CHECK,
        Depends(ip_rate_limit("refresh", lambda: get_settings().refresh_rate_per_ip_per_minute)),
    ],
)
async def refresh(
    response: Response,
    refresh_token: str | None = Depends(_refresh_cookie),
    session: AsyncSession = Depends(get_session),
) -> TokenOut:
    tokens = await service.refresh(session, refresh_token)
    _set_refresh_cookie(response, tokens)
    return _token_out(tokens)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, dependencies=_ORIGIN_CHECK)
async def logout(
    response: Response,
    refresh_token: str | None = Depends(_refresh_cookie),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.logout(session, refresh_token)
    _clear_refresh_cookie(response)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT, dependencies=_ORIGIN_CHECK)
async def logout_all(
    response: Response,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.logout_all(session, user)
    _clear_refresh_cookie(response)


@router.post("/change-password", response_model=TokenOut, dependencies=_ORIGIN_CHECK)
async def change_password(
    data: ChangePasswordIn,
    response: Response,
    user: User = Depends(get_user_for_password_change),
    session: AsyncSession = Depends(get_session),
) -> TokenOut:
    tokens = await service.change_password(session, user, data.current_password, data.new_password)
    _set_refresh_cookie(response, tokens)
    return _token_out(tokens)


@router.get("/me", response_model=MeOut)
async def me(principal: Principal = Depends(get_principal)) -> MeOut:
    user = principal.user
    return MeOut(
        id=user.id,
        full_name=user.full_name,
        phone=user.phone,
        username=user.username,
        email=user.email,
        user_type=user.user_type,
        branch_id=user.branch_id,
        role_id=user.role_id,
        role_name=user.role.name,
        is_owner=user.is_owner,
        data_scope=principal.data_scope.value,
        can_change_password=user.can_change_password,
        permissions=sorted(principal.permissions),
    )
