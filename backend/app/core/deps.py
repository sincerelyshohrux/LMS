"""Authentication dependencies."""

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.errors import Forbidden, Unauthorized
from app.core.permissions import Principal, resolve_permissions
from app.core.security import TokenClaims, TokenType, decode_token
from app.modules.users.models import User

bearer_scheme = HTTPBearer(auto_error=False, description="Access token from /auth/login")


async def _load_user(session: AsyncSession, claims: TokenClaims) -> User:
    user = await session.scalar(select(User).where(User.id == claims.user_id))
    if user is None or not user.is_active or user.token_version != claims.version:
        raise Unauthorized("TOKEN_INVALID", "Session is no longer valid")
    return user


def _credentials(creds: HTTPAuthorizationCredentials | None) -> str:
    if creds is None or creds.scheme.lower() != "bearer":
        raise Unauthorized("NOT_AUTHENTICATED", "Authentication required")
    return creds.credentials


async def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_session),
) -> User:
    """Full access only. A limited password-change token is rejected here."""
    claims = decode_token(_credentials(creds), {TokenType.ACCESS, TokenType.PASSWORD_CHANGE})
    user = await _load_user(session, claims)
    if claims.type == TokenType.PASSWORD_CHANGE or user.must_change_password:
        raise Forbidden("PASSWORD_CHANGE_REQUIRED", "You must change your password first")
    return user


async def get_user_for_password_change(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_session),
) -> User:
    """Accepts both normal and limited tokens. Used only by POST /auth/change-password."""
    claims = decode_token(_credentials(creds), {TokenType.ACCESS, TokenType.PASSWORD_CHANGE})
    return await _load_user(session, claims)


async def get_principal(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Principal:
    return Principal(user=user, permissions=await resolve_permissions(session, user))
