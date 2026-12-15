"""System License and System Settings ORM models."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import uuid

from sqlalchemy import Boolean, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UTC_DATETIME, UUID_CHAR36, utcnow_naive


class SystemLicense(Base):
    """Stores active Medhavat Technologies subscription key & decoded claims."""

    __tablename__ = "system_license"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID_CHAR36, primary_key=True, default=uuid.uuid4
    )
    license_key: Mapped[str] = mapped_column(Text, nullable=False)
    client_name: Mapped[str] = mapped_column(String(150), nullable=False)
    max_users: Mapped[int] = mapped_column(Integer, nullable=False)
    bound_host: Mapped[str | None] = mapped_column(String(255), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(UTC_DATETIME, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    activated_at: Mapped[datetime] = mapped_column(
        UTC_DATETIME, nullable=False, default=utcnow_naive
    )


class SystemSettings(Base):
    """Singleton (id=1) configurable client organization rules."""

    __tablename__ = "system_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    company_name: Mapped[str] = mapped_column(String(150), nullable=False)
    cycle_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="FORTNIGHT"
    )
    daily_max_hours: Mapped[Decimal] = mapped_column(
        Numeric(4, 2), nullable=False, default=Decimal("8.00")
    )
    weekly_target_hours: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("40.00")
    )
    overtime_allowed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    max_daily_hard_cap: Mapped[Decimal] = mapped_column(
        Numeric(4, 2), nullable=False, default=Decimal("16.00")
    )
    submission_deadline_day: Mapped[str] = mapped_column(
        String(20), nullable=False, default="FRIDAY"
    )
