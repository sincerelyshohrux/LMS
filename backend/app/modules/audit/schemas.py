import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class UserBriefOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    user_type: str
    role_name: str


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_id: uuid.UUID | None
    actor: UserBriefOut | None = None
    branch_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: str | None
    changes: dict[str, Any] | None
    ip: str | None
    user_agent: str | None
    request_id: str | None
    created_at: datetime


class LoginHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: uuid.UUID | None
    user: UserBriefOut | None = None
    attempted_identifier: str
    success: bool
    failure_reason: str | None
    ip: str | None
    user_agent: str | None
    created_at: datetime


class StaffActivityOut(BaseModel):
    user_id: uuid.UUID
    full_name: str
    username: str | None
    role_name: str
    branch_id: uuid.UUID | None
    is_active: bool
    last_login_at: datetime | None
    logins: int
    failed_logins: int
    actions: int
    last_action_at: datetime | None
