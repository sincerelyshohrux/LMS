"""Error monitoring without an outside service.

Server errors (unhandled exceptions) and errors reported by browsers are written to the JSON
log and kept in a capped Redis list, so owners can see recent problems in the app. Entries
hold no request bodies and no query strings (those may carry personal data); browser paths
contain only opaque ids.
"""

import json
import logging
from datetime import UTC, datetime
from typing import Any

from app.core.context import get_request_context
from app.core.redis import get_redis

KEY = "monitoring:errors"
KEEP = 300
logger = logging.getLogger("app.monitoring")


def _clip(value: str | None, size: int) -> str | None:
    return value[:size] if value else value


async def record(source: str, kind: str, message: str, **extra: Any) -> None:
    """Store one error; never raises (monitoring must not break the request)."""
    ctx = get_request_context()
    entry = {
        "at": datetime.now(UTC).isoformat(),
        "source": source,
        "kind": _clip(kind, 120),
        "message": _clip(message, 500),
        "request_id": ctx.request_id,
        **{k: v for k, v in extra.items() if v is not None},
    }
    try:
        async with get_redis().pipeline(transaction=False) as pipe:
            pipe.lpush(KEY, json.dumps(entry, ensure_ascii=False))
            pipe.ltrim(KEY, 0, KEEP - 1)
            await pipe.execute()
    except Exception:
        logger.warning("could not store an error entry", exc_info=True)


async def recent(limit: int) -> list[dict[str, Any]]:
    async with get_redis().pipeline(transaction=False) as pipe:
        pipe.lrange(KEY, 0, limit - 1)
        (raw,) = await pipe.execute()
    out: list[dict[str, Any]] = []
    for item in raw:
        try:
            out.append(json.loads(item))
        except ValueError:
            continue
    return out
