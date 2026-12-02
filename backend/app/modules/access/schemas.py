import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.access.models import OverrideEffect

StaffScope = Literal["all", "branch", "own_groups"]


class PermissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    category: str
    description: str
    is_dangerous: bool


class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    is_system: bool
    user_type: str
    data_scope: str
    permissions: list[str]


class RoleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=64)
    description: str | None = Field(default=None, max_length=255)
    data_scope: StaffScope = "branch"
    permissions: list[str] = Field(default_factory=list, max_length=200)


class RoleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=64)
    description: str | None = Field(default=None, max_length=255)
    data_scope: StaffScope | None = None
    permissions: list[str] | None = Field(default=None, max_length=200)


class OverrideIn(BaseModel):
    code: str
    effect: OverrideEffect


class OverridesUpdate(BaseModel):
    overrides: list[OverrideIn] = Field(max_length=200)


class UserPermissionsOut(BaseModel):
    user_id: uuid.UUID
    role_id: uuid.UUID
    role_permissions: list[str]
    overrides: list[OverrideIn]
    effective: list[str]
