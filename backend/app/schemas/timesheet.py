"""Pydantic schemas for weekly/fortnightly timesheets and manager approvals."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Dict, List, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.domain_validation import (
    DomainValidationError,
    validate_adjustment_comment,
    validate_quarter_hour_increment,
)


TimesheetStatus = Literal["DRAFT", "PENDING", "APPROVED", "ADJUSTMENT_REQUESTED"]


class TimesheetEntryInput(BaseModel):
    """Single project-date hours entry submitted in a timesheet draft save."""

    model_config = ConfigDict(extra="forbid")

    project_id: uuid.UUID
    work_date: date
    hours: Decimal
    task_note: str | None = Field(default=None, max_length=255)

    @field_validator("hours")
    @classmethod
    def _validate_hours_increment(cls, value: Decimal) -> Decimal:
        try:
            return validate_quarter_hour_increment(value)
        except DomainValidationError as exc:
            raise ValueError(exc.message) from exc


class TimesheetDraftSaveRequest(BaseModel):
    """Payload for saving a draft or adjustment-requested timesheet grid."""

    model_config = ConfigDict(extra="forbid")

    entries: List[TimesheetEntryInput] = Field(default_factory=list)
    notes: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def _validate_unique_project_dates(self) -> TimesheetDraftSaveRequest:
        seen: set[tuple[uuid.UUID, date]] = set()
        for entry in self.entries:
            key = (entry.project_id, entry.work_date)
            if key in seen:
                raise ValueError(
                    f"Duplicate timesheet entry for project {entry.project_id} on {entry.work_date.isoformat()}."
                )
            seen.add(key)
        return self


class TimesheetEntryResponse(BaseModel):
    """Serialized timesheet entry cell."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID | None = None
    project_id: uuid.UUID
    work_date: date
    hours: Decimal
    task_note: str | None = None


class TimesheetProjectRow(BaseModel):
    """Project row inside the weekly timesheet grid."""

    model_config = ConfigDict(from_attributes=True)

    project_id: uuid.UUID
    project_code: str
    project_name: str
    is_billable: bool
    daily_hours: Dict[str, Decimal]
    daily_notes: Dict[str, str | None]
    row_total: Decimal


class FortnightProgressSummary(BaseModel):
    """Two-week fortnightly progress rollup attached to a timesheet grid."""

    model_config = ConfigDict(from_attributes=True)

    cycle_type: str
    period_code: str
    week1_hours: Decimal
    week2_hours: Decimal
    combined_hours: Decimal
    target_hours: Decimal
    progress_pct: Decimal


class TimesheetGridResponse(BaseModel):
    """Complete weekly timesheet grid response for UI rendering."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    employee_name: str
    employee_code: str
    period_code: str
    week_start_date: date
    week_end_date: date
    status: str
    notes: str | None
    adjustment_comment: str | None
    submitted_at: datetime | None
    approved_by: uuid.UUID | None
    approved_at: datetime | None
    rows: List[TimesheetProjectRow]
    daily_totals: Dict[str, Decimal]
    total_hours: Decimal
    approved_leave_dates: List[date]
    holidays: List[date]
    fortnight_progress: FortnightProgressSummary


class AdjustmentRequestInput(BaseModel):
    """Mandatory comment payload when a manager returns a timesheet for adjustment."""

    model_config = ConfigDict(extra="forbid")

    comment: str = Field(min_length=1, max_length=2000)

    @field_validator("comment")
    @classmethod
    def _validate_comment(cls, value: str) -> str:
        try:
            return validate_adjustment_comment(value)
        except DomainValidationError as exc:
            raise ValueError(exc.message) from exc


class PendingApprovalItem(BaseModel):
    """Summary item for timesheets awaiting manager/admin approval."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    employee_code: str
    employee_name: str
    employee_email: str
    period_code: str
    week_start_date: date
    week_end_date: date
    total_hours: Decimal
    status: str
    notes: str | None
    submitted_at: datetime | None
