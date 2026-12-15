"""Pydantic schemas for leave balances, leave requests, and company holidays."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


LeaveType = Literal["ANNUAL", "CASUAL", "SICK"]
LeaveStatus = Literal["PENDING", "APPROVED", "REJECTED", "CANCELLED"]
LeaveReviewDecision = Literal["APPROVED", "REJECTED"]


class LeaveBalanceResponse(BaseModel):
    """Employee leave balance breakdown for a calendar year."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    year: int
    annual_days: Decimal
    casual_days: Decimal
    sick_days: Decimal
    total_days: Decimal


class LeaveBalanceUpdateRequest(BaseModel):
    """Admin request payload for adjusting an employee's yearly leave balances."""

    model_config = ConfigDict(extra="forbid")

    year: int = Field(ge=2000, le=2100)
    annual_days: Decimal | None = Field(default=None, ge=Decimal("0.0"), le=Decimal("365.0"))
    casual_days: Decimal | None = Field(default=None, ge=Decimal("0.0"), le=Decimal("365.0"))
    sick_days: Decimal | None = Field(default=None, ge=Decimal("0.0"), le=Decimal("365.0"))


class LeaveRequestCreate(BaseModel):
    """Payload for submitting a new leave request."""

    model_config = ConfigDict(extra="forbid")

    leave_type: LeaveType
    start_date: date
    end_date: date
    reason: str = Field(min_length=3, max_length=2000)

    @field_validator("reason", mode="before")
    @classmethod
    def _strip_reason(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @model_validator(mode="after")
    def _validate_date_range(self) -> LeaveRequestCreate:
        if self.end_date < self.start_date:
            raise ValueError("end_date must be greater than or equal to start_date.")
        return self


class LeaveRequestReviewInput(BaseModel):
    """Payload for approving or rejecting a pending leave request."""

    model_config = ConfigDict(extra="forbid")

    status: LeaveReviewDecision


class LeaveRequestResponse(BaseModel):
    """Serialized leave request record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    employee_name: str | None = None
    leave_type: str
    start_date: date
    end_date: date
    total_days: Decimal
    reason: str
    status: str
    reviewed_by: uuid.UUID | None = None


class HolidayCreateRequest(BaseModel):
    """Payload for adding a company holiday to the calendar."""

    model_config = ConfigDict(extra="forbid")

    holiday_date: date
    name: str = Field(min_length=2, max_length=120)
    is_optional: bool = False

    @field_validator("name", mode="before")
    @classmethod
    def _strip_name(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class HolidayResponse(BaseModel):
    """Serialized company holiday entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    holiday_date: date
    name: str
    is_optional: bool
