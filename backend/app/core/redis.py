"""Shared async Redis client and a fixed-window rate limiter."""

import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_redis: Redis | None = None


def get_redis() -> Redis:
    global _redis
    if _redis is None:
        _redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    return _redis


async def close_redis() -> None:
    global _redis
    if _redis is not None:
        await _redis.aclose()
    _redis = None


async def hit_rate_limit(key: str, limit: int, window_seconds: int = 60) -> bool:
    """Count one hit; return True if the limit is exceeded.

    Fails open when Redis is unavailable: account lockout (stored in PostgreSQL) still
    protects passwords, so an outage should not block all logins.
    """
    redis = get_redis()
    try:
        async with redis.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, window_seconds, nx=True)
            count, _ = await pipe.execute()
    except RedisError:
        logger.warning("rate limiter unavailable", extra={"key_prefix": key.split(":")[0]})
        return False
    return int(count) > limit
