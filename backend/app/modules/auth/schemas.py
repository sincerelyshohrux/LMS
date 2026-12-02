import uuid
from typing import Literal

from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    identifier: str = Field(min_length=3, max_length=64, description="Phone (+998...) or username")
    password: str = Field(min_length=1, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_in: int
    # "full" = normal session; "password_change" = only POST /auth/change-password works.
    scope: Literal["full", "password_change"]


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class MeOut(BaseModel):
    id: uuid.UUID
    full_name: str
    phone: str | None
    username: str | None
    email: str | None
    user_type: str
    branch_id: uuid.UUID | None
    role_id: uuid.UUID
    role_name: str
    is_owner: bool
    data_scope: str
    can_change_password: bool
    permissions: list[str]
