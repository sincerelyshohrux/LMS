"""Audit helper. Call `record_audit` inside the service transaction, before commit."""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import get_request_context
from app.modules.audit.models import AuditLog

# Defence in depth: services pass explicit allow-listed snapshots, but any key that
# looks secret is still dropped before it reaches the audit log.
_SECRET_MARKERS = ("password", "hash", "token", "secret")


def _scrub(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: _scrub(v)
            for k, v in value.items()
            if not any(marker in str(k).lower() for marker in _SECRET_MARKERS)
        }
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    if isinstance(value, uuid.UUID):
        return str(value)
    return value


def diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Keep only changed keys, as {"before": {...}, "after": {...}}."""
    keys = [k for k in after if before.get(k) != after.get(k)]
    return {"before": {k: before.get(k) for k in keys}, "after": {k: after[k] for k in keys}}


def record_audit(
    session: AsyncSession,
    *,
    actor_id: uuid.UUID | None,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | str | None = None,
    branch_id: uuid.UUID | None = None,
    changes: dict[str, Any] | None = None,
) -> None:
    ctx = get_request_context()
    session.add(
        AuditLog(
            actor_id=actor_id,
            branch_id=branch_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            changes=_scrub(changes) if changes is not None else None,
            ip=ctx.ip,
            user_agent=ctx.user_agent,
            request_id=ctx.request_id,
        )
    )
