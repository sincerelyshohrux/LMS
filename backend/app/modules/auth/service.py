"""Login, token issuing/rotation, logout and self-service password change."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.config import get_settings
from app.core.context import get_request_context
from app.core.errors import BadRequest, Forbidden, TooManyRequests, Unauthorized
from app.core.redis import hit_rate_limit
from app.core.security import (
    TokenType,
    burn_verify_time,
    create_token,
    decode_token,
    hash_password,
    looks_like_phone,
    normalize_phone,
    password_needs_rehash,
    validate_password_policy,
    verify_password,
)
from app.modules.audit.models import LoginHistory
from app.modules.auth.models import RefreshToken
from app.modules.branches.models import Branch
from app.modules.users.models import User


@dataclass(frozen=True)
class IssuedTokens:
    access_token: str
    access_expires_in: int
    scope: str  # "full" | "password_change"
    refresh_token: str | None = None
    refresh_expires_at: datetime | None = None


def _invalid_credentials() -> Unauthorized:
    return Unauthorized("INVALID_CREDENTIALS", "Login or password is incorrect")


def _normalize_identifier(raw: str) -> tuple[str, str]:
    """Return (kind, value) where kind is 'phone' or 'username'."""
    raw = raw.strip()
    if looks_like_phone(raw):
        return "phone", normalize_phone(raw) or raw
    return "username", raw.lower()


def _record_attempt(
    session: AsyncSession,
    identifier: str,
    user: User | None,
    success: bool,
    reason: str | None = None,
) -> None:
    ctx = get_request_context()
    session.add(
        LoginHistory(
            user_id=user.id if user else None,
            attempted_identifier=identifier[:64],
            success=success,
            failure_reason=reason,
            ip=ctx.ip,
            user_agent=ctx.user_agent,
        )
    )


async def _issue_full_tokens(
    session: AsyncSession, user: User, family_id: uuid.UUID | None = None
) -> tuple[IssuedTokens, RefreshToken]:
    settings = get_settings()
    access_ttl = timedelta(minutes=settings.access_token_ttl_minutes)
    access, _ = create_token(
        user_id=user.id, token_type=TokenType.ACCESS, version=user.token_version, ttl=access_ttl
    )
    family = family_id or uuid.uuid4()
    refresh, claims = create_token(
        user_id=user.id,
        token_type=TokenType.REFRESH,
        version=user.token_version,
        ttl=timedelta(days=settings.refresh_token_ttl_days),
        family_id=family,
    )
    ctx = get_request_context()
    row = RefreshToken(
        jti=claims.jti,
        user_id=user.id,
        family_id=family,
        expires_at=claims.expires_at,
        ip=ctx.ip,
        user_agent=ctx.user_agent,
    )
    session.add(row)
    tokens = IssuedTokens(
        access_token=access,
        access_expires_in=int(access_ttl.total_seconds()),
        scope="full",
        refresh_token=refresh,
        refresh_expires_at=claims.expires_at,
    )
    return tokens, row


def _issue_password_change_token(user: User) -> IssuedTokens:
    ttl = timedelta(minutes=get_settings().password_change_token_ttl_minutes)
    token, _ = create_token(
        user_id=user.id, token_type=TokenType.PASSWORD_CHANGE, version=user.token_version, ttl=ttl
    )
    return IssuedTokens(
        access_token=token, access_expires_in=int(ttl.total_seconds()), scope="password_change"
    )


async def login(session: AsyncSession, raw_identifier: str, password: str) -> IssuedTokens:
    settings = get_settings()
    kind, identifier = _normalize_identifier(raw_identifier)
    ip = get_request_context().ip or "unknown"

    ip_limited = await hit_rate_limit(f"rl:login:ip:{ip}", settings.login_rate_per_ip_per_minute)
    id_limited = await hit_rate_limit(
        f"rl:login:id:{identifier}", settings.login_rate_per_identifier_per_minute
    )
    if ip_limited or id_limited:
        _record_attempt(session, identifier, None, False, "rate_limited")
        await session.commit()
        raise TooManyRequests(
            "RATE_LIMITED", "Too many login attempts", headers={"Retry-After": "60"}
        )

    column = User.phone if kind == "phone" else User.username
    user = await session.scalar(select(User).where(column == identifier).with_for_update())
    now = datetime.now(UTC)

    if user is None:
        burn_verify_time(password)  # same timing as a wrong password
        _record_attempt(session, identifier, None, False, "invalid_credentials")
        await session.commit()
        raise _invalid_credentials()

    if user.locked_until is not None and user.locked_until > now:
        retry_after = int((user.locked_until - now).total_seconds()) + 1
        _record_attempt(session, identifier, user, False, "locked")
        await session.commit()
        raise TooManyRequests(
            "ACCOUNT_LOCKED",
            "Too many failed attempts, try again later",
            details={"retry_after": retry_after},
            headers={"Retry-After": str(retry_after)},
        )

    if not verify_password(user.password_hash, password):
        user.failed_login_count += 1
        locked = user.failed_login_count >= settings.login_max_failures
        if locked:
            user.locked_until = now + timedelta(minutes=settings.login_lockout_minutes)
            user.failed_login_count = 0
        _record_attempt(session, identifier, user, False, "invalid_credentials")
        await session.commit()
        raise _invalid_credentials()

    if not user.is_active:
        _record_attempt(session, identifier, user, False, "inactive")
        await session.commit()
        raise _invalid_credentials()  # do not reveal that the account exists

    if user.branch_id is not None:
        branch = await session.get(Branch, user.branch_id)
        if branch is None or not branch.is_active:
            _record_attempt(session, identifier, user, False, "branch_inactive")
            await session.commit()
            raise Forbidden("BRANCH_INACTIVE", "Your branch is not active")

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    _record_attempt(session, identifier, user, True)

    if user.must_change_password:
        tokens = _issue_password_change_token(user)
    else:
        tokens, _ = await _issue_full_tokens(session, user)
    await session.commit()
    return tokens


async def _revoke_family(session: AsyncSession, family_id: uuid.UUID) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


async def refresh(session: AsyncSession, refresh_token: str | None) -> IssuedTokens:
    if not refresh_token:
        raise Unauthorized("SESSION_EXPIRED", "No active session")
    try:
        claims = decode_token(refresh_token, {TokenType.REFRESH})
    except Unauthorized as exc:
        raise Unauthorized("SESSION_EXPIRED", "Session expired, please log in") from exc

    row = await session.scalar(
        select(RefreshToken).where(RefreshToken.jti == claims.jti).with_for_update()
    )
    if row is None:
        raise Unauthorized("SESSION_EXPIRED", "Session expired, please log in")

    if row.revoked_at is not None:
        if row.replaced_by is not None:
            # A rotated token was used again: it was probably stolen. Kill the whole family.
            await _revoke_family(session, row.family_id)
            record_audit(
                session,
                actor_id=row.user_id,
                action="auth.refresh_reuse_detected",
                entity_type="user",
                entity_id=row.user_id,
            )
            await session.commit()
        raise Unauthorized("SESSION_REVOKED", "Session was revoked, please log in")

    user = await session.get(User, row.user_id)
    if (
        user is None
        or not user.is_active
        or user.token_version != claims.version
        or user.must_change_password
    ):
        row.revoked_at = datetime.now(UTC)
        await session.commit()
        raise Unauthorized("SESSION_REVOKED", "Session was revoked, please log in")

    tokens, new_row = await _issue_full_tokens(session, user, family_id=row.family_id)
    row.revoked_at = datetime.now(UTC)
    row.replaced_by = new_row.jti
    await session.commit()
    return tokens


async def logout(session: AsyncSession, refresh_token: str | None) -> None:
    """Revoke the current refresh token. Idempotent; never fails."""
    if not refresh_token:
        return
    try:
        claims = decode_token(refresh_token, {TokenType.REFRESH})
    except Unauthorized:
        return
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.jti == claims.jti, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await session.commit()


async def logout_all(session: AsyncSession, user: User) -> None:
    user.token_version += 1
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    record_audit(
        session, actor_id=user.id, action="auth.logout_all", entity_type="user", entity_id=user.id
    )
    await session.commit()


async def change_password(
    session: AsyncSession, user: User, current_password: str, new_password: str
) -> IssuedTokens:
    if not user.can_change_password:
        raise Forbidden("PASSWORD_CHANGE_NOT_ALLOWED", "You cannot change your password")
    if await hit_rate_limit(f"rl:pwchange:{user.id}", limit=5, window_seconds=300):
        raise TooManyRequests(
            "RATE_LIMITED", "Too many attempts, try again later", headers={"Retry-After": "300"}
        )
    if not verify_password(user.password_hash, current_password):
        raise BadRequest("INVALID_CURRENT_PASSWORD", "Current password is incorrect")
    if new_password == current_password:
        raise BadRequest("PASSWORD_REUSED", "New password must differ from the current one")
    validate_password_policy(new_password, username=user.username, phone=user.phone)

    was_forced = user.must_change_password
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.password_changed_at = datetime.now(UTC)
    # Log out every other session (SPEC FIX-9).
    user.token_version += 1
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    record_audit(
        session,
        actor_id=user.id,
        action="password.change",
        entity_type="user",
        entity_id=user.id,
        branch_id=user.branch_id,
        changes={"forced": was_forced},
    )
    tokens, _ = await _issue_full_tokens(session, user)
    await session.commit()
    return tokens
