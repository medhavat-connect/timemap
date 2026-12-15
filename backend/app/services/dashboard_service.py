"""Executive & Employee Dashboard Summary Analytics Service."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, List

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.leave import Holiday, LeaveBalance, LeaveRequest
from app.models.system import SystemSettings
from app.models.timesheet import Timesheet, TimesheetEntry
from app.models.user import User
from app.schemas.dashboard import (
    DailyHoursBarPoint,
    DashboardSummaryResponse,
    LeaveBalanceBreakdown,
    RecentTimesheetItem,
)
from app.schemas.leave import HolidayResponse
from app.services.timesheet_service import (
    align_to_monday,
    compute_period_code_and_fortnight_weeks,
)


DAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _resolve_reference_monday(period: str, week_start: date | None) -> date:
    if week_start is not None:
        return align_to_monday(week_start)
    cleaned = (period or "current").strip().lower()
    if cleaned in {"current", "now", "this_week"}:
        return align_to_monday(datetime.now(timezone.utc).date())
    try:
        parsed = date.fromisoformat(cleaned)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "DASHBOARD_INVALID_PERIOD",
                "detail": "period must be 'current' or an ISO date (YYYY-MM-DD).",
            },
        ) from exc
    return align_to_monday(parsed)


async def get_dashboard_summary(
    db: AsyncSession,
    *,
    current_user: User,
    period: str = "current",
    week_start: date | None = None,
) -> DashboardSummaryResponse:
    """Aggregate KPI cards, daily bar chart data, upcoming holidays, and recent timesheets."""
    settings_row = (
        await db.execute(select(SystemSettings).where(SystemSettings.id == 1))
    ).scalar_one_or_none()
    if settings_row is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "SETUP_REQUIRED",
                "detail": "System settings are not initialized.",
            },
        )

    monday = _resolve_reference_monday(period, week_start)
    sunday = monday + timedelta(days=6)
    period_code, w1_start, w2_start = compute_period_code_and_fortnight_weeks(
        monday, settings_row.cycle_type
    )

    cycle_type = settings_row.cycle_type.upper()
    if cycle_type == "WEEKLY":
        cycle_start, cycle_end = monday, sunday
        target_hours = Decimal(str(settings_row.weekly_target_hours)).quantize(
            Decimal("0.01")
        )
    else:
        cycle_start, cycle_end = w1_start, w2_start + timedelta(days=6)
        target_hours = (
            Decimal(str(settings_row.weekly_target_hours)) * Decimal("2")
        ).quantize(Decimal("0.01"))

    # 1. Hours logged in the active weekly/fortnightly cycle
    cycle_logged_raw = (
        await db.execute(
            select(func.coalesce(func.sum(TimesheetEntry.hours), 0))
            .join(Timesheet, Timesheet.id == TimesheetEntry.timesheet_id)
            .where(
                Timesheet.user_id == current_user.id,
                TimesheetEntry.work_date >= cycle_start,
                TimesheetEntry.work_date <= cycle_end,
            )
        )
    ).scalar_one()
    hours_logged = Decimal(str(cycle_logged_raw)).quantize(Decimal("0.01"))

    utilization_pct = (
        ((hours_logged / target_hours) * Decimal("100")).quantize(Decimal("0.1"))
        if target_hours > Decimal("0.00")
        else Decimal("0.0")
    )

    # 2. Pending approvals count (team/org review queue for approvers, own pending items for employees)
    role_perms = set(current_user.role.permissions if current_user.role else [])
    is_org_admin = (
        current_user.is_super_admin or "*" in role_perms or "users:manage" in role_perms
    )
    can_approve_ts = is_org_admin or "timesheet:approve" in role_perms
    can_approve_lv = is_org_admin or "leave:approve" in role_perms

    pending_approvals = 0
    if can_approve_ts or can_approve_lv:
        if can_approve_ts:
            ts_stmt = select(func.count(Timesheet.id)).join(
                User, User.id == Timesheet.user_id
            ).where(Timesheet.status == "PENDING")
            if not is_org_admin:
                ts_stmt = ts_stmt.where(User.manager_id == current_user.id)
            pending_approvals += int((await db.execute(ts_stmt)).scalar_one() or 0)

        if can_approve_lv:
            lv_stmt = select(func.count(LeaveRequest.id)).join(
                User, User.id == LeaveRequest.user_id
            ).where(LeaveRequest.status == "PENDING")
            if not is_org_admin:
                lv_stmt = lv_stmt.where(User.manager_id == current_user.id)
            pending_approvals += int((await db.execute(lv_stmt)).scalar_one() or 0)
    else:
        own_ts = int(
            (
                await db.execute(
                    select(func.count(Timesheet.id)).where(
                        Timesheet.user_id == current_user.id,
                        Timesheet.status == "PENDING",
                    )
                )
            ).scalar_one()
            or 0
        )
        own_lv = int(
            (
                await db.execute(
                    select(func.count(LeaveRequest.id)).where(
                        LeaveRequest.user_id == current_user.id,
                        LeaveRequest.status == "PENDING",
                    )
                )
            ).scalar_one()
            or 0
        )
        pending_approvals = own_ts + own_lv

    # 3. Leave balance (Annual + Casual + Sick) for reference year
    bal_row = (
        await db.execute(
            select(LeaveBalance).where(
                LeaveBalance.user_id == current_user.id,
                LeaveBalance.year == monday.year,
            )
        )
    ).scalar_one_or_none()

    annual = (
        Decimal(str(bal_row.annual_days)).quantize(Decimal("0.1"))
        if bal_row
        else Decimal("0.0")
    )
    casual = (
        Decimal(str(bal_row.casual_days)).quantize(Decimal("0.1"))
        if bal_row
        else Decimal("0.0")
    )
    sick = (
        Decimal(str(bal_row.sick_days)).quantize(Decimal("0.1"))
        if bal_row
        else Decimal("0.0")
    )
    total_leave_balance = (annual + casual + sick).quantize(Decimal("0.1"))

    # 4. Daily bar chart (Mon..Sun of reference week: logged_hours vs target_hours)
    week_entries_rows = (
        await db.execute(
            select(
                TimesheetEntry.work_date,
                func.coalesce(func.sum(TimesheetEntry.hours), 0),
            )
            .join(Timesheet, Timesheet.id == TimesheetEntry.timesheet_id)
            .where(
                Timesheet.user_id == current_user.id,
                TimesheetEntry.work_date >= monday,
                TimesheetEntry.work_date <= sunday,
            )
            .group_by(TimesheetEntry.work_date)
        )
    ).all()
    logged_by_date: Dict[date, Decimal] = {
        d: Decimal(str(total)).quantize(Decimal("0.01"))
        for d, total in week_entries_rows
    }

    week_holidays = set(
        (
            await db.execute(
                select(Holiday.holiday_date).where(
                    Holiday.holiday_date >= monday,
                    Holiday.holiday_date <= sunday,
                    Holiday.is_optional.is_(False),
                )
            )
        )
        .scalars()
        .all()
    )
    approved_leaves = (
        await db.execute(
            select(LeaveRequest).where(
                LeaveRequest.user_id == current_user.id,
                LeaveRequest.status == "APPROVED",
                LeaveRequest.start_date <= sunday,
                LeaveRequest.end_date >= monday,
            )
        )
    ).scalars().all()
    approved_leave_days = set()
    for lr in approved_leaves:
        cur = max(lr.start_date, monday)
        end = min(lr.end_date, sunday)
        while cur <= end:
            approved_leave_days.add(cur)
            cur += timedelta(days=1)

    daily_target_standard = Decimal(str(settings_row.daily_max_hours)).quantize(
        Decimal("0.01")
    )
    daily_bar_chart: List[DailyHoursBarPoint] = []
    for idx in range(7):
        day_date = monday + timedelta(days=idx)
        is_non_working = (
            day_date.weekday() >= 5
            or day_date in week_holidays
            or day_date in approved_leave_days
        )
        daily_bar_chart.append(
            DailyHoursBarPoint(
                work_date=day_date,
                day_label=DAY_LABELS[idx],
                logged_hours=logged_by_date.get(day_date, Decimal("0.00")),
                target_hours=Decimal("0.00")
                if is_non_working
                else daily_target_standard,
            )
        )

    # 5. Upcoming holidays (next 5 from today)
    today = datetime.now(timezone.utc).date()
    upcoming_holiday_rows = (
        await db.execute(
            select(Holiday)
            .where(Holiday.holiday_date >= today)
            .order_by(Holiday.holiday_date.asc())
            .limit(5)
        )
    ).scalars().all()
    upcoming_holidays = [
        HolidayResponse.model_validate(h) for h in upcoming_holiday_rows
    ]

    # 6. Recent timesheets (latest 5 for current_user)
    recent_ts_rows = (
        await db.execute(
            select(Timesheet)
            .where(Timesheet.user_id == current_user.id)
            .order_by(Timesheet.week_start_date.desc())
            .limit(5)
        )
    ).scalars().all()
    recent_timesheets = [
        RecentTimesheetItem(
            id=ts.id,
            period_code=ts.period_code,
            week_start_date=ts.week_start_date,
            week_end_date=ts.week_end_date,
            total_hours=Decimal(str(ts.total_hours)).quantize(Decimal("0.01")),
            status=ts.status,
            submitted_at=ts.submitted_at,
            approved_at=ts.approved_at,
        )
        for ts in recent_ts_rows
    ]

    return DashboardSummaryResponse(
        period=period,
        cycle_type=settings_row.cycle_type,
        period_code=period_code,
        hours_logged=hours_logged,
        target_hours=target_hours,
        pending_approvals=pending_approvals,
        leave_balance=total_leave_balance,
        leave_balance_breakdown=LeaveBalanceBreakdown(
            annual_days=annual,
            casual_days=casual,
            sick_days=sick,
            total_days=total_leave_balance,
        ),
        utilization_pct=utilization_pct,
        daily_bar_chart=daily_bar_chart,
        upcoming_holidays=upcoming_holidays,
        recent_timesheets=recent_timesheets,
    )
