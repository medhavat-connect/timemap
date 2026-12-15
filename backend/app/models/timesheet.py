"""Timesheets and Timesheet Entries ORM models."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import List
import uuid

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, UTC_DATETIME, UUID_CHAR36


class Timesheet(Base):
    """Weekly or fortnightly timesheet header."""

    __tablename__ = "timesheets"
    __table_args__ = (
        UniqueConstraint("user_id", "week_start_date", name="uq_timesheets_user_week_start"),
        Index("ix_timesheets_status_week_start", "status", "week_start_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID_CHAR36, primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID_CHAR36,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    period_code: Mapped[str] = mapped_column(String(20), nullable=False)
    week_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    week_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_hours: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00")
    )
    status: Mapped[str] = mapped_column(String(25), nullable=False, default="DRAFT")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    adjustment_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID_CHAR36,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)

    entries: Mapped[List["TimesheetEntry"]] = relationship(
        "TimesheetEntry",
        back_populates="timesheet",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class TimesheetEntry(Base):
    """Individual daily project hour cell inside a timesheet."""

    __tablename__ = "timesheet_entries"
    __table_args__ = (
        UniqueConstraint(
            "timesheet_id",
            "project_id",
            "work_date",
            name="uq_timesheet_entries_sheet_project_date",
        ),
        CheckConstraint(
            "hours >= 0 AND hours <= 24",
            name="hours_between_0_and_24",
        ),
        Index("ix_timesheet_entries_project_work_date", "project_id", "work_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID_CHAR36, primary_key=True, default=uuid.uuid4
    )
    timesheet_id: Mapped[uuid.UUID] = mapped_column(
        UUID_CHAR36,
        ForeignKey("timesheets.id", ondelete="CASCADE"),
        nullable=False,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID_CHAR36,
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    work_date: Mapped[date] = mapped_column(Date, nullable=False)
    hours: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    task_note: Mapped[str | None] = mapped_column(String(255), nullable=True)

    timesheet: Mapped["Timesheet"] = relationship(
        "Timesheet", back_populates="entries"
    )
