"""Permission resolution, caching and the `require_permission` dependency.

Effective permissions = role permissions + grants - denies (deny wins).
Owners bypass every check. Permissions are never embedded in the JWT; they are resolved
per request and cached in Redis. The cache entry stores the role id and role version, so
editing a role template invalidates every holder at once without scanning users.
"""

import json
import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from fastapi import Depends
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import Forbidden
from app.core.redis import get_redis
from app.modules.access.models import DataScope, OverrideEffect, UserPermission
from app.modules.access.registry import ALL_CODES
from app.modules.users.models import User

logger = logging.getLogger(__name__)


def _cache_key(user_id: uuid.UUID) -> str:
    return f"perm:{user_id}"


async def compute_permissions(session: AsyncSession, user: User) -> frozenset[str]:
    if user.is_owner:
        return ALL_CODES
    if user.is_student:
        return frozenset()  # students act through ownership checks, not permissions
    overrides = (
        await session.execute(
            select(UserPermission.permission_code, UserPermission.effect).where(
                UserPermission.user_id == user.id
            )
        )
    ).all()
    grants = {code for code, effect in overrides if effect == OverrideEffect.GRANT}
    denies = {code for code, effect in overrides if effect == OverrideEffect.DENY}
    return frozenset(((user.role.permission_codes | grants) - denies) & ALL_CODES)


async def resolve_permissions(session: AsyncSession, user: User) -> frozenset[str]:
    if user.is_owner:
        return ALL_CODES
    redis = get_redis()
    key = _cache_key(user.id)
    try:
        raw = await redis.get(key)
        if raw:
            cached = json.loads(raw)
            if cached["role_id"] == str(user.role_id) and cached["rv"] == user.role.version:
                return frozenset(cached["codes"])
    except (RedisError, ValueError, KeyError):
        logger.warning("permission cache read failed")

    codes = await compute_permissions(session, user)
    try:
        await redis.set(
            key,
            json.dumps(
                {"role_id": str(user.role_id), "rv": user.role.version, "codes": sorted(codes)}
            ),
            ex=get_settings().permission_cache_ttl_seconds,
        )
    except RedisError:
        logger.warning("permission cache write failed")
    return codes


async def invalidate_permissions(*user_ids: uuid.UUID) -> None:
    """Call AFTER commit; otherwise a concurrent request may re-cache stale data."""
    if not user_ids:
        return
    try:
        await get_redis().delete(*(_cache_key(uid) for uid in user_ids))
    except RedisError:
        # Entries expire after permission_cache_ttl_seconds anyway.
        logger.error("permission cache invalidation failed", extra={"users": len(user_ids)})


@dataclass(frozen=True)
class Principal:
    """The authenticated user plus their effective permissions for this request."""

    user: User
    permissions: frozenset[str]

    @property
    def id(self) -> uuid.UUID:
        return self.user.id

    @property
    def is_owner(self) -> bool:
        return self.user.is_owner

    @property
    def data_scope(self) -> DataScope:
        return DataScope.ALL if self.is_owner else DataScope(self.user.role.data_scope)

    def has(self, code: str) -> bool:
        return self.is_owner or code in self.permissions


def require_permission(code: str) -> Callable[..., Awaitable[Principal]]:
    if code not in ALL_CODES:
        raise ValueError(f"Unknown permission code: {code}")

    from app.core.deps import get_principal  # local import: deps imports this module

    async def dependency(principal: Principal = Depends(get_principal)) -> Principal:
        if not principal.has(code):
            raise Forbidden(
                "PERMISSION_DENIED", "You do not have permission", details={"permission": code}
            )
        return principal

    return dependency
