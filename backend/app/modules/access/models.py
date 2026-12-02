import uuid
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin, UUIDPkMixin


class UserType(StrEnum):
    OWNER = "owner"
    STAFF = "staff"
    STUDENT = "student"


class DataScope(StrEnum):
    ALL = "all"  # every branch
    BRANCH = "branch"  # the user's own branch
    OWN_GROUPS = "own_groups"  # groups the user teaches (Phase 2)
    SELF = "self"  # only the user's own records (students)


class OverrideEffect(StrEnum):
    GRANT = "grant"
    DENY = "deny"


class Permission(TimestampMixin, Base):
    __tablename__ = "permissions"

    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    category: Mapped[str] = mapped_column(String(32))
    description: Mapped[str] = mapped_column(String(255))
    is_dangerous: Mapped[bool] = mapped_column(default=False, server_default="false")


class Role(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "roles"
    __table_args__ = (
        CheckConstraint("user_type IN ('owner', 'staff', 'student')", name="user_type"),
        CheckConstraint("data_scope IN ('all', 'branch', 'own_groups', 'self')", name="data_scope"),
    )

    name: Mapped[str] = mapped_column(String(64), unique=True)
    description: Mapped[str | None] = mapped_column(String(255))
    is_system: Mapped[bool] = mapped_column(default=False, server_default="false")
    user_type: Mapped[str] = mapped_column(String(16))
    data_scope: Mapped[str] = mapped_column(String(16))
    # Bumped on every permission change; part of the permission cache entry.
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", use_alter=True), index=True
    )

    permissions: Mapped[list["RolePermission"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def permission_codes(self) -> set[str]:
        return {rp.permission_code for rp in self.permissions}


class RolePermission(Base):
    __tablename__ = "role_permissions"

    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True
    )
    permission_code: Mapped[str] = mapped_column(
        ForeignKey("permissions.code", ondelete="CASCADE"), primary_key=True, index=True
    )


class UserPermission(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "user_permissions"
    __table_args__ = (
        UniqueConstraint("user_id", "permission_code"),
        CheckConstraint("effect IN ('grant', 'deny')", name="effect"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    permission_code: Mapped[str] = mapped_column(
        ForeignKey("permissions.code", ondelete="CASCADE"), index=True
    )
    effect: Mapped[str] = mapped_column(String(8))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
