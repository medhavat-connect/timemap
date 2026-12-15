"""Pydantic schemas for dashboard analytics and summary KPIs."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import List

from pydantic import BaseModel, ConfigDict

from app.schemas.leave import HolidayResponse


class DailyHoursBarPoint(BaseModel):
    """Single day data point for the dashboard daily logged vs. target bar chart."""

    model_config = ConfigDict(from_attributes=True)

    work_date: date
    day_label: str
    logged_hours: Decimal
    target_hours: Decimal


class LeaveBalanceBreakdown(BaseModel):
    """Leave balance breakdown embedded in dashboard summary."""

    model_config = ConfigDict(from_attributes=True)

    annual_days: Decimal
    casual_days: Decimal
    sick_days: Decimal
    total_days: Decimal


class RecentTimesheetItem(BaseModel):
    """Recent timesheet status item shown on the dashboard."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    period_code: str
    week_start_date: date
    week_end_date: date
    total_hours: Decimal
    status: str
    submitted_at: datetime | None
    approved_at: datetime | None


class DashboardSummaryResponse(BaseModel):
    """KPI metrics, chart series, holidays, and recent timesheets for the dashboard."""

    model_config = ConfigDict(from_attributes=True)

    period: str
    cycle_type: str
    period_code: str
    hours_logged: Decimal
    target_hours: Decimal
    pending_approvals: int
    leave_balance: Decimal
    leave_balance_breakdown: LeaveBalanceBreakdown
    utilization_pct: Decimal
    daily_bar_chart: List[DailyHoursBarPoint]
    upcoming_holidays: List[HolidayResponse]
    recent_timesheets: List[RecentTimesheetItem]
