"""Pure domain validation rules for Timemap timesheets, approvals, and leave management."""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Sequence


class DomainValidationError(Exception):
    """Domain business-rule violation carrying a structured error code and HTTP status."""

    def __init__(self, message: str, *, code: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


def validate_quarter_hour_increment(hours: Decimal) -> Decimal:
    """Ensure logged hours are in [0.00, 24.00] and exact 0.25-hour (15-min) increments."""
    if not hours.is_finite() or hours < Decimal("0.00") or hours > Decimal("24.00"):
        raise DomainValidationError(
            "Hours must be between 0.00 and 24.00.",
            code="TIMESHEET_HOURS_OUT_OF_RANGE",
            status_code=422,
        )
    scaled = hours * 4
    if scaled != scaled.to_integral_value():
        raise DomainValidationError(
            "Hours must be in increments of 0.25 (15 minutes).",
            code="TIMESHEET_INVALID_HOUR_INCREMENT",
            status_code=422,
        )
    return hours.quantize(Decimal("0.01"))


def ensure_timesheet_editable(status: str) -> None:
    """Reject mutations on timesheets locked in PENDING or APPROVED status."""
    if status in {"PENDING", "APPROVED"}:
        raise DomainValidationError(
            "Timesheet Locked",
            code="TIMESHEET_LOCKED",
            status_code=403,
        )


def validate_work_date_in_week(
    work_date: date,
    week_start_date: date,
    week_end_date: date,
) -> None:
    """Ensure a timesheet entry's work_date falls within the timesheet period."""
    if not (week_start_date <= work_date <= week_end_date):
        raise DomainValidationError(
            f"Work date {work_date.isoformat()} is outside timesheet period "
            f"{week_start_date.isoformat()} to {week_end_date.isoformat()}.",
            code="TIMESHEET_DATE_OUT_OF_PERIOD",
            status_code=422,
        )


def validate_timesheet_daily_and_leave_rules(
    *,
    entries: Sequence[tuple[uuid.UUID, date, Decimal]],
    assigned_project_ids: set[uuid.UUID],
    approved_leave_dates: set[date],
    max_daily_hard_cap: Decimal,
    daily_max_hours: Decimal,
    weekly_target_hours: Decimal,
    overtime_allowed: bool,
) -> dict[date, Decimal]:
    """Validate project assignment, increments, leave conflicts, daily caps, and overtime rules."""
    daily_totals: dict[date, Decimal] = {}

    for project_id, work_date, hours in entries:
        if project_id not in assigned_project_ids:
            raise DomainValidationError(
                f"Project {project_id} is not assigned to the employee.",
                code="TIMESHEET_PROJECT_NOT_ASSIGNED",
                status_code=403,
            )

        validated_hours = validate_quarter_hour_increment(hours)

        if validated_hours > Decimal("0.00") and work_date in approved_leave_dates:
            raise DomainValidationError(
                f"Cannot log hours on approved leave date {work_date.isoformat()}.",
                code="TIMESHEET_CONFLICTS_WITH_APPROVED_LEAVE",
                status_code=422,
            )

        daily_totals[work_date] = (
            daily_totals.get(work_date, Decimal("0.00")) + validated_hours
        )

    for work_date, day_total in daily_totals.items():
        if day_total > max_daily_hard_cap:
            raise DomainValidationError(
                f"Daily total {day_total} on {work_date.isoformat()} exceeds hard cap "
                f"of {max_daily_hard_cap} hours.",
                code="TIMESHEET_DAILY_HARD_CAP_EXCEEDED",
                status_code=422,
            )
        if not overtime_allowed and day_total > daily_max_hours:
            raise DomainValidationError(
                f"Daily total {day_total} on {work_date.isoformat()} exceeds "
                f"{daily_max_hours} hours and overtime is disabled.",
                code="TIMESHEET_OVERTIME_NOT_ALLOWED",
                status_code=422,
            )

    weekly_total = sum(daily_totals.values(), Decimal("0.00"))
    if not overtime_allowed and weekly_total > weekly_target_hours:
        raise DomainValidationError(
            f"Weekly total {weekly_total} exceeds target {weekly_target_hours} hours "
            "and overtime is disabled.",
            code="TIMESHEET_OVERTIME_NOT_ALLOWED",
            status_code=422,
        )

    return daily_totals


def validate_adjustment_comment(comment: str) -> str:
    """Trim an adjustment request comment and enforce a minimum length of 10 characters."""
    trimmed = comment.strip()
    if len(trimmed) < 10:
        raise DomainValidationError(
            "Adjustment request comment must be at least 10 characters.",
            code="APPROVAL_COMMENT_TOO_SHORT",
            status_code=422,
        )
    return trimmed


def calculate_working_leave_days(
    start_date: date,
    end_date: date,
    company_holiday_dates: set[date],
) -> Decimal:
    """Count inclusive working days between start_date and end_date excluding weekends and holidays."""
    if end_date < start_date:
        raise DomainValidationError(
            "end_date must be greater than or equal to start_date.",
            code="LEAVE_INVALID_DATE_RANGE",
            status_code=422,
        )

    total_span = (end_date - start_date).days + 1
    working_days = 0
    for offset in range(total_span):
        current = start_date + timedelta(days=offset)
        if current.weekday() < 5 and current not in company_holiday_dates:
            working_days += 1

    if working_days == 0:
        raise DomainValidationError(
            "Selected date range contains zero working days after excluding weekends and company holidays.",
            code="LEAVE_ZERO_WORKING_DAYS",
            status_code=422,
        )

    return Decimal(str(working_days)).quantize(Decimal("0.1"))


def validate_leave_balance_and_overlap(
    *,
    total_days: Decimal,
    available_balance: Decimal,
    leave_type: str,
    has_overlap: bool,
) -> None:
    """Block overlapping leave requests or requests exceeding available leave balance."""
    if has_overlap:
        raise DomainValidationError(
            "Leave dates overlap with an existing PENDING or APPROVED leave request.",
            code="LEAVE_OVERLAPPING_REQUEST",
            status_code=409,
        )

    if total_days > available_balance:
        raise DomainValidationError(
            f"Insufficient {leave_type} leave balance ({available_balance} available, {total_days} requested).",
            code="LEAVE_INSUFFICIENT_BALANCE",
            status_code=422,
        )
