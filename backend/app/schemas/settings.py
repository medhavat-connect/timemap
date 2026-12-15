"""Pydantic v2 schemas for System Settings (/api/v1/settings)."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


CycleType = Literal["WEEKLY", "FORTNIGHT"]
WeekdayName = Literal[
    "MONDAY",
    "TUESDAY",
    "WEDNESDAY",
    "THURSDAY",
    "FRIDAY",
    "SATURDAY",
    "SUNDAY",
]


class SystemSettingsResponse(BaseModel):
    """Serialized singleton SystemSettings configuration."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company_name: str
    cycle_type: CycleType
    daily_max_hours: Decimal
    weekly_target_hours: Decimal
    overtime_allowed: bool
    max_daily_hard_cap: Decimal
    submission_deadline_day: WeekdayName


class SystemSettingsUpdateRequest(BaseModel):
    """Partial update payload for PATCH /api/v1/settings."""

    model_config = ConfigDict(extra="forbid")

    company_name: str | None = Field(default=None, min_length=2, max_length=150)
    cycle_type: CycleType | None = None
    daily_max_hours: Decimal | None = Field(
        default=None, gt=Decimal("0.00"), le=Decimal("24.00")
    )
    weekly_target_hours: Decimal | None = Field(
        default=None, gt=Decimal("0.00"), le=Decimal("168.00")
    )
    overtime_allowed: bool | None = None
    max_daily_hard_cap: Decimal | None = Field(
        default=None, gt=Decimal("0.00"), le=Decimal("24.00")
    )
    submission_deadline_day: WeekdayName | None = None

    @field_validator("company_name")
    @classmethod
    def _clean_company_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("company_name must be at least 2 characters.")
        return cleaned
