import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin, UUIDPkMixin
from app.modules.access.models import Role, UserType


class User(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("user_type IN ('owner', 'staff', 'student')", name="user_type"),
        CheckConstraint("phone IS NOT NULL OR username IS NOT NULL", name="login_identifier"),
        CheckConstraint("user_type = 'owner' OR branch_id IS NOT NULL", name="branch_required"),
        # A student with must_change_password would be locked out forever (see SPEC FIX-6).
        CheckConstraint(
            "user_type <> 'student' OR (NOT can_change_password AND NOT must_change_password)",
            name="student_password_flags",
        ),
        Index("ix_users_user_type_is_active", "user_type", "is_active"),
    )

    branch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("branches.id"), index=True)
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id"), index=True)
    user_type: Mapped[str] = mapped_column(String(16))
    full_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(13), unique=True)
    username: Mapped[str | None] = mapped_column(String(32), unique=True)
    email: Mapped[str | None] = mapped_column(String(254))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")
    must_change_password: Mapped[bool] = mapped_column(default=False, server_default="false")
    can_change_password: Mapped[bool] = mapped_column(default=True, server_default="true")
    token_version: Mapped[int] = mapped_column(default=0, server_default="0")
    failed_login_count: Mapped[int] = mapped_column(default=0, server_default="0")
    locked_until: Mapped[datetime | None]
    last_login_at: Mapped[datetime | None]
    password_changed_at: Mapped[datetime | None]
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)

    role: Mapped[Role] = relationship(lazy="joined", innerjoin=True, foreign_keys=[role_id])

    @property
    def is_owner(self) -> bool:
        return self.user_type == UserType.OWNER

    @property
    def is_student(self) -> bool:
        return self.user_type == UserType.STUDENT
