"""RBAC Roles and Users ORM models."""

from __future__ import annotations

from datetime import datetime
from typing import Any, List
import uuid

from sqlalchemy import Boolean, ForeignKey, Index, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, UTC_DATETIME, UUID_CHAR36, utcnow_naive


class Role(Base):
    """Dynamic RBAC role with JSON permission arrays."""

    __tablename__ = "roles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID_CHAR36, primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    permissions: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    is_system_role: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    users: Mapped[List["User"]] = relationship("User", back_populates="role")


class User(Base):
    """Employee, Manager, Admin, or Super Admin user account."""

    __tablename__ = "users"
    __table_args__ = (
        Index("ix_users_role_is_active", "role_id", "is_active"),
        Index("ix_users_manager_id", "manager_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID_CHAR36, primary_key=True, default=uuid.uuid4
    )
    employee_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(
        String(180), unique=True, index=True, nullable=False
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID_CHAR36,
        ForeignKey("roles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    manager_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_CHAR36,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_super_admin: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        UTC_DATETIME, nullable=False, default=utcnow_naive
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTC_DATETIME, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )

    role: Mapped["Role"] = relationship("Role", back_populates="users")
    manager: Mapped["User | None"] = relationship(
        "User", remote_side="User.id", backref="direct_reports"
    )
