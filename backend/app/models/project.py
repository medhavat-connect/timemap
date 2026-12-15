"""Projects and Project Assignments ORM models."""

from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUID_CHAR36


class Project(Base):
    """Billable or internal client project."""

    __tablename__ = "projects"
    __table_args__ = (Index("ix_projects_status_billable", "status", "is_billable"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID_CHAR36, primary_key=True, default=uuid.uuid4
    )
    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    client_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_billable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")


class ProjectAssignment(Base):
    """Many-to-many link assigning users to projects."""

    __tablename__ = "project_assignments"
    __table_args__ = (
        UniqueConstraint("user_id", "project_id", name="uq_project_assignments_user_project"),
        Index("ix_project_assignments_project_id", "project_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID_CHAR36, primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID_CHAR36,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID_CHAR36,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
