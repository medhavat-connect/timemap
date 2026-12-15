"""Weekly & Fortnightly Timesheet Grid and Manager/Admin Approval Workflow Service."""

from __future__ import annotations

from datetime import date, timedelta, timezone, datetime
from decimal import Decimal
from typing import Dict, List, NoReturn, Set, Tuple
import uuid

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.domain_validation import (
    DomainValidationError,
    ensure_timesheet_editable,
    validate_adjustment_comment,
    validate_timesheet_daily_and_leave_rules,
    validate_work_date_in_week,
)
from app.db.base import utcnow_naive
from app.models.leave import Holiday, LeaveRequest
from app.models.project import Project, ProjectAssignment
from app.models.system import SystemSettings
from app.models.timesheet import Timesheet, TimesheetEntry
from app.models.user import User
from app.schemas.timesheet import (
    AdjustmentRequestInput,
    FortnightProgressSummary,
    PendingApprovalItem,
    TimesheetDraftSaveRequest,
    TimesheetGridResponse,
    TimesheetProjectRow,
)
from app.services.audit_service import record_audit_log
from app.services.webhook_service import webhook_dispatcher


def _raise_domain_http(exc: DomainValidationError) -> NoReturn:
    raise HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "detail": exc.message},
    ) from exc


def align_to_monday(target_date: date | None = None) -> date:
    """Normalize any calendar date to the Monday of its ISO week."""
    d = target_date or datetime.now(timezone.utc).date()
    return d - timedelta(days=d.weekday())


FORTNIGHT_EPOCH_MONDAY = date(2024, 1, 1)  # Monday anchor for continuous 14-day fortnight pairing


def compute_period_code_and_fortnight_weeks(
    week_start: date, cycle_type: str
) -> Tuple[str, date, date]:
    """Return (period_code, week1_start, week2_start) for WEEKLY or FORTNIGHT cycles.

    Uses a continuous 14-day epoch anchor so 53-week ISO year boundaries never mispair weeks.
    """
    if cycle_type.upper() == "WEEKLY":
        iso_year, iso_week, _ = week_start.isocalendar()
        return f"W{iso_week:02d}-{iso_year}", week_start, week_start

    weeks_since_epoch = (week_start - FORTNIGHT_EPOCH_MONDAY).days // 7
    if weeks_since_epoch % 2 == 0:
        w1_start = week_start
        w2_start = week_start + timedelta(days=7)
    else:
        w1_start = week_start - timedelta(days=7)
        w2_start = week_start

    fortnight_num = (w1_start.timetuple().tm_yday - 1) // 14 + 1
    period_code = f"F{fortnight_num:02d}-{w1_start.year}"
    return period_code, w1_start, w2_start


async def _load_system_settings(db: AsyncSession) -> SystemSettings:
    row = (
        await db.execute(select(SystemSettings).where(SystemSettings.id == 1))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "SETUP_REQUIRED",
                "detail": "System settings are not initialized.",
            },
        )
    return row


async def _get_assigned_active_projects(
    db: AsyncSession, user_id: uuid.UUID
) -> Dict[uuid.UUID, Project]:
    rows = (
        await db.execute(
            select(Project)
            .join(ProjectAssignment, ProjectAssignment.project_id == Project.id)
            .where(
                ProjectAssignment.user_id == user_id,
                Project.status == "ACTIVE",
            )
            .order_by(Project.code.asc())
        )
    ).scalars().all()
    return {p.id: p for p in rows}


async def _get_approved_leave_dates_in_range(
    db: AsyncSession, user_id: uuid.UUID, start_d: date, end_d: date
) -> Set[date]:
    leaves = (
        await db.execute(
            select(LeaveRequest).where(
                LeaveRequest.user_id == user_id,
                LeaveRequest.status == "APPROVED",
                LeaveRequest.start_date <= end_d,
                LeaveRequest.end_date >= start_d,
            )
        )
    ).scalars().all()

    holidays_set = await _get_company_holiday_dates_in_range(db, start_d, end_d)
    covered: Set[date] = set()
    for lr in leaves:
        cursor = max(lr.start_date, start_d)
        stop = min(lr.end_date, end_d)
        while cursor <= stop:
            # Working days covered by approved full-day leave (exclude weekends & non-optional holidays)
            if cursor.weekday() < 5 and cursor not in holidays_set:
                covered.add(cursor)
            cursor += timedelta(days=1)
    return covered


async def _get_company_holiday_dates_in_range(
    db: AsyncSession, start_d: date, end_d: date, *, include_optional: bool = False
) -> Set[date]:
    stmt = select(Holiday.holiday_date).where(
        Holiday.holiday_date >= start_d,
        Holiday.holiday_date <= end_d,
    )
    if not include_optional:
        stmt = stmt.where(Holiday.is_optional.is_(False))
    return set((await db.execute(stmt)).scalars().all())


async def _build_grid_response(
    db: AsyncSession,
    timesheet: Timesheet,
    owner: User,
    settings_row: SystemSettings,
) -> TimesheetGridResponse:
    week_days = [
        timesheet.week_start_date + timedelta(days=offset) for offset in range(7)
    ]
    assigned_projects = await _get_assigned_active_projects(db, owner.id)

    # Also include any project already referenced by saved entries on this timesheet
    entry_project_ids = {e.project_id for e in timesheet.entries}
    missing_proj_ids = entry_project_ids - set(assigned_projects.keys())
    extra_projects: Dict[uuid.UUID, Project] = {}
    if missing_proj_ids:
        extra_rows = (
            await db.execute(
                select(Project).where(Project.id.in_(missing_proj_ids))
            )
        ).scalars().all()
        extra_projects = {p.id: p for p in extra_rows}

    all_projects = {**assigned_projects, **extra_projects}
    ordered_projects = sorted(all_projects.values(), key=lambda p: p.code)

    entries_by_key: Dict[Tuple[uuid.UUID, date], TimesheetEntry] = {
        (e.project_id, e.work_date): e for e in timesheet.entries
    }

    daily_totals: Dict[str, Decimal] = {
        d.isoformat(): Decimal("0.00") for d in week_days
    }
    rows: List[TimesheetProjectRow] = []

    for proj in ordered_projects:
        daily_hours: Dict[str, Decimal] = {}
        daily_notes: Dict[str, str | None] = {}
        row_sum = Decimal("0.00")
        for d in week_days:
            iso_d = d.isoformat()
            entry = entries_by_key.get((proj.id, d))
            hrs = (
                Decimal(str(entry.hours)).quantize(Decimal("0.01"))
                if entry
                else Decimal("0.00")
            )
            daily_hours[iso_d] = hrs
            daily_notes[iso_d] = entry.task_note if entry else None
            row_sum += hrs
            daily_totals[iso_d] += hrs

        rows.append(
            TimesheetProjectRow(
                project_id=proj.id,
                project_code=proj.code,
                project_name=proj.name,
                is_billable=proj.is_billable,
                daily_hours=daily_hours,
                daily_notes=daily_notes,
                row_total=row_sum.quantize(Decimal("0.01")),
            )
        )

    grand_total = sum(daily_totals.values(), Decimal("0.00")).quantize(
        Decimal("0.01")
    )

    period_code, w1_start, w2_start = compute_period_code_and_fortnight_weeks(
        timesheet.week_start_date, settings_row.cycle_type
    )
    if settings_row.cycle_type.upper() == "WEEKLY":
        w1_hours = grand_total
        w2_hours = Decimal("0.00")
        combined = grand_total
        target = Decimal(str(settings_row.weekly_target_hours)).quantize(
            Decimal("0.01")
        )
    else:
        partner_start = w2_start if timesheet.week_start_date == w1_start else w1_start
        partner_total_raw = (
            await db.execute(
                select(Timesheet.total_hours).where(
                    Timesheet.user_id == owner.id,
                    Timesheet.week_start_date == partner_start,
                )
            )
        ).scalar_one_or_none()
        partner_hours = (
            Decimal(str(partner_total_raw)).quantize(Decimal("0.01"))
            if partner_total_raw is not None
            else Decimal("0.00")
        )
        if timesheet.week_start_date == w1_start:
            w1_hours, w2_hours = grand_total, partner_hours
        else:
            w1_hours, w2_hours = partner_hours, grand_total
        combined = (w1_hours + w2_hours).quantize(Decimal("0.01"))
        target = (
            Decimal(str(settings_row.weekly_target_hours)) * Decimal("2")
        ).quantize(Decimal("0.01"))

    progress_pct = (
        ((combined / target) * Decimal("100")).quantize(Decimal("0.1"))
        if target > Decimal("0.00")
        else Decimal("0.0")
    )

    approved_leaves = sorted(
        await _get_approved_leave_dates_in_range(
            db, owner.id, timesheet.week_start_date, timesheet.week_end_date
        )
    )
    holiday_dates = sorted(
        await _get_company_holiday_dates_in_range(
            db,
            timesheet.week_start_date,
            timesheet.week_end_date,
            include_optional=True,
        )
    )

    return TimesheetGridResponse(
        id=timesheet.id,
        user_id=owner.id,
        employee_name=owner.full_name,
        employee_code=owner.employee_code,
        period_code=timesheet.period_code or period_code,
        week_start_date=timesheet.week_start_date,
        week_end_date=timesheet.week_end_date,
        status=timesheet.status,
        notes=timesheet.notes,
        adjustment_comment=timesheet.adjustment_comment,
        submitted_at=timesheet.submitted_at,
        approved_by=timesheet.approved_by,
        approved_at=timesheet.approved_at,
        rows=rows,
        daily_totals=daily_totals,
        total_hours=grand_total,
        approved_leave_dates=approved_leaves,
        holidays=holiday_dates,
        fortnight_progress=FortnightProgressSummary(
            cycle_type=settings_row.cycle_type,
            period_code=period_code,
            week1_hours=w1_hours,
            week2_hours=w2_hours,
            combined_hours=combined,
            target_hours=target,
            progress_pct=progress_pct,
        ),
    )


async def get_or_initialize_timesheet(
    db: AsyncSession,
    *,
    current_user: User,
    week_start: date | None = None,
) -> TimesheetGridResponse:
    """Fetch or lazily create the user's weekly timesheet grid for week_start."""
    settings_row = await _load_system_settings(db)
    monday = align_to_monday(week_start)
    sunday = monday + timedelta(days=6)
    period_code, _, _ = compute_period_code_and_fortnight_weeks(
        monday, settings_row.cycle_type
    )

    sheet = (
        await db.execute(
            select(Timesheet)
            .options(selectinload(Timesheet.entries))
            .where(
                Timesheet.user_id == current_user.id,
                Timesheet.week_start_date == monday,
            )
        )
    ).scalar_one_or_none()

    if sheet is None:
        sheet = Timesheet(
            user_id=current_user.id,
            period_code=period_code,
            week_start_date=monday,
            week_end_date=sunday,
            total_hours=Decimal("0.00"),
            status="DRAFT",
        )
        db.add(sheet)
        await db.commit()
        sheet = (
            await db.execute(
                select(Timesheet)
                .options(selectinload(Timesheet.entries))
                .where(Timesheet.id == sheet.id)
            )
        ).scalar_one()

    return await _build_grid_response(db, sheet, current_user, settings_row)


async def get_timesheet_detail(
    db: AsyncSession,
    timesheet_id: uuid.UUID,
    *,
    current_user: User,
) -> TimesheetGridResponse:
    """Inspect a timesheet by ID (owner, direct manager with timesheet:approve, or admin)."""
    sheet = (
        await db.execute(
            select(Timesheet)
            .options(selectinload(Timesheet.entries))
            .where(Timesheet.id == timesheet_id)
        )
    ).scalar_one_or_none()
    if sheet is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TIMESHEET_NOT_FOUND", "detail": "Timesheet not found."},
        )

    owner = (
        await db.execute(select(User).where(User.id == sheet.user_id))
    ).scalar_one()

    role_perms = set(current_user.role.permissions if current_user.role else [])
    is_admin = current_user.is_super_admin or "*" in role_perms or "users:manage" in role_perms
    is_authorized_manager = (
        "timesheet:approve" in role_perms and owner.manager_id == current_user.id
    )

    if sheet.user_id != current_user.id and not (is_admin or is_authorized_manager):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "FORBIDDEN_INSUFFICIENT_PERMISSIONS",
                "detail": "Insufficient permissions to view this timesheet.",
            },
        )

    settings_row = await _load_system_settings(db)
    return await _build_grid_response(db, sheet, owner, settings_row)


async def save_timesheet_draft(
    db: AsyncSession,
    timesheet_id: uuid.UUID,
    payload: TimesheetDraftSaveRequest,
    *,
    current_user: User,
    client_ip: str | None = None,
) -> TimesheetGridResponse:
    """Validate and save timesheet hours matrix + optional notes while status is DRAFT or ADJUSTMENT_REQUESTED."""
    sheet = (
        await db.execute(
            select(Timesheet)
            .options(selectinload(Timesheet.entries))
            .where(Timesheet.id == timesheet_id)
        )
    ).scalar_one_or_none()
    if sheet is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TIMESHEET_NOT_FOUND", "detail": "Timesheet not found."},
        )

    if sheet.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "TIMESHEET_NOT_OWNER",
                "detail": "You can only edit your own timesheet.",
            },
        )

    try:
        ensure_timesheet_editable(sheet.status)
        for item in payload.entries:
            validate_work_date_in_week(
                item.work_date, sheet.week_start_date, sheet.week_end_date
            )
    except DomainValidationError as exc:
        _raise_domain_http(exc)

    settings_row = await _load_system_settings(db)
    assigned_projects = await _get_assigned_active_projects(db, current_user.id)
    approved_leave_dates = await _get_approved_leave_dates_in_range(
        db, current_user.id, sheet.week_start_date, sheet.week_end_date
    )

    entry_tuples = [
        (item.project_id, item.work_date, item.hours) for item in payload.entries
    ]
    try:
        daily_totals = validate_timesheet_daily_and_leave_rules(
            entries=entry_tuples,
            assigned_project_ids=set(assigned_projects.keys()),
            approved_leave_dates=approved_leave_dates,
            max_daily_hard_cap=Decimal(str(settings_row.max_daily_hard_cap)),
            daily_max_hours=Decimal(str(settings_row.daily_max_hours)),
            weekly_target_hours=Decimal(str(settings_row.weekly_target_hours)),
            overtime_allowed=bool(settings_row.overtime_allowed),
        )
    except DomainValidationError as exc:
        _raise_domain_http(exc)

    await db.execute(
        delete(TimesheetEntry).where(TimesheetEntry.timesheet_id == sheet.id)
    )
    for item in payload.entries:
        if item.hours > Decimal("0.00") or (item.task_note and item.task_note.strip()):
            db.add(
                TimesheetEntry(
                    timesheet_id=sheet.id,
                    project_id=item.project_id,
                    work_date=item.work_date,
                    hours=item.hours,
                    task_note=item.task_note.strip() if item.task_note else None,
                )
            )

    new_total = sum(daily_totals.values(), Decimal("0.00")).quantize(Decimal("0.01"))
    sheet.total_hours = new_total
    if "notes" in payload.model_fields_set:
        sheet.notes = payload.notes

    record_audit_log(
        db,
        actor_id=current_user.id,
        action="TIMESHEET_DRAFT_SAVED",
        entity_type="timesheets",
        entity_id=sheet.id,
        ip_address=client_ip,
        payload_diff={
            "period_code": sheet.period_code,
            "total_hours": str(new_total),
            "entry_count": len(payload.entries),
        },
    )
    await db.commit()

    refreshed = (
        await db.execute(
            select(Timesheet)
            .options(selectinload(Timesheet.entries))
            .where(Timesheet.id == sheet.id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    return await _build_grid_response(db, refreshed, current_user, settings_row)


async def submit_timesheet_for_approval(
    db: AsyncSession,
    timesheet_id: uuid.UUID,
    *,
    current_user: User,
    client_ip: str | None = None,
) -> TimesheetGridResponse:
    """Re-validate business rules and lock timesheet in PENDING state for approval."""
    sheet = (
        await db.execute(
            select(Timesheet)
            .options(selectinload(Timesheet.entries))
            .where(Timesheet.id == timesheet_id)
        )
    ).scalar_one_or_none()
    if sheet is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TIMESHEET_NOT_FOUND", "detail": "Timesheet not found."},
        )

    if sheet.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "TIMESHEET_NOT_OWNER",
                "detail": "You can only submit your own timesheet.",
            },
        )

    try:
        ensure_timesheet_editable(sheet.status)
    except DomainValidationError as exc:
        _raise_domain_http(exc)

    settings_row = await _load_system_settings(db)
    assigned_projects = await _get_assigned_active_projects(db, current_user.id)
    approved_leave_dates = await _get_approved_leave_dates_in_range(
        db, current_user.id, sheet.week_start_date, sheet.week_end_date
    )

    entry_tuples = [
        (e.project_id, e.work_date, Decimal(str(e.hours))) for e in sheet.entries
    ]
    try:
        daily_totals = validate_timesheet_daily_and_leave_rules(
            entries=entry_tuples,
            assigned_project_ids=set(assigned_projects.keys()),
            approved_leave_dates=approved_leave_dates,
            max_daily_hard_cap=Decimal(str(settings_row.max_daily_hard_cap)),
            daily_max_hours=Decimal(str(settings_row.daily_max_hours)),
            weekly_target_hours=Decimal(str(settings_row.weekly_target_hours)),
            overtime_allowed=bool(settings_row.overtime_allowed),
        )
    except DomainValidationError as exc:
        _raise_domain_http(exc)

    previous_status = sheet.status
    sheet.total_hours = sum(daily_totals.values(), Decimal("0.00")).quantize(
        Decimal("0.01")
    )
    sheet.status = "PENDING"
    sheet.submitted_at = utcnow_naive()

    record_audit_log(
        db,
        actor_id=current_user.id,
        action="TIMESHEET_SUBMITTED",
        entity_type="timesheets",
        entity_id=sheet.id,
        ip_address=client_ip,
        payload_diff={
            "previous_status": previous_status,
            "new_status": "PENDING",
            "total_hours": str(sheet.total_hours),
        },
    )
    await db.commit()
    await db.refresh(sheet)

    await webhook_dispatcher.dispatch_event(
        db,
        event_type="timesheet.submitted",
        event_data={
            "timesheet_id": str(sheet.id),
            "user_id": str(current_user.id),
            "employee_code": current_user.employee_code,
            "period_code": sheet.period_code,
            "week_start_date": sheet.week_start_date.isoformat(),
            "week_end_date": sheet.week_end_date.isoformat(),
            "total_hours": str(sheet.total_hours),
            "status": sheet.status,
            "submitted_at": sheet.submitted_at.isoformat() if sheet.submitted_at else None,
        },
    )
    return await _build_grid_response(db, sheet, current_user, settings_row)


def _has_org_wide_approval_scope(user: User) -> bool:
    role_perms = set(user.role.permissions if user.role else [])
    return user.is_super_admin or "*" in role_perms or "users:manage" in role_perms


async def list_pending_approvals(
    db: AsyncSession, *, reviewer: User
) -> List[PendingApprovalItem]:
    """List PENDING timesheets awaiting reviewer's approval (direct reports for Manager, org-wide for Admin)."""
    stmt = (
        select(Timesheet, User)
        .join(User, User.id == Timesheet.user_id)
        .where(Timesheet.status == "PENDING")
        .order_by(Timesheet.submitted_at.asc(), Timesheet.week_start_date.desc())
    )
    if not _has_org_wide_approval_scope(reviewer):
        stmt = stmt.where(User.manager_id == reviewer.id)

    rows = (await db.execute(stmt)).all()
    return [
        PendingApprovalItem(
            id=ts.id,
            user_id=owner.id,
            employee_code=owner.employee_code,
            employee_name=owner.full_name,
            employee_email=owner.email,
            period_code=ts.period_code,
            week_start_date=ts.week_start_date,
            week_end_date=ts.week_end_date,
            total_hours=Decimal(str(ts.total_hours)).quantize(Decimal("0.01")),
            status=ts.status,
            notes=ts.notes,
            submitted_at=ts.submitted_at,
        )
        for ts, owner in rows
    ]


async def _load_timesheet_for_review(
    db: AsyncSession, timesheet_id: uuid.UUID, *, reviewer: User
) -> Tuple[Timesheet, User]:
    sheet = (
        await db.execute(
            select(Timesheet)
            .options(selectinload(Timesheet.entries))
            .where(Timesheet.id == timesheet_id)
        )
    ).scalar_one_or_none()
    if sheet is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TIMESHEET_NOT_FOUND", "detail": "Timesheet not found."},
        )

    owner = (
        await db.execute(select(User).where(User.id == sheet.user_id))
    ).scalar_one()

    org_wide = _has_org_wide_approval_scope(reviewer)
    if not org_wide:
        if owner.id == reviewer.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "APPROVAL_SELF_REVIEW_FORBIDDEN",
                    "detail": "Managers cannot approve or review their own timesheets.",
                },
            )
        if owner.manager_id != reviewer.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "APPROVAL_NOT_DIRECT_REPORT",
                    "detail": "You can only review timesheets for your direct reports.",
                },
            )

    if sheet.status != "PENDING":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "APPROVAL_INVALID_STATUS",
                "detail": f"Only PENDING timesheets can be reviewed (current status: {sheet.status}).",
            },
        )
    return sheet, owner


async def approve_timesheet(
    db: AsyncSession,
    timesheet_id: uuid.UUID,
    *,
    reviewer: User,
    client_ip: str | None = None,
) -> TimesheetGridResponse:
    """Approve a PENDING timesheet, permanently locking it as read-only."""
    sheet, owner = await _load_timesheet_for_review(
        db, timesheet_id, reviewer=reviewer
    )
    settings_row = await _load_system_settings(db)

    now_utc = utcnow_naive()
    sheet.status = "APPROVED"
    sheet.approved_by = reviewer.id
    sheet.approved_at = now_utc

    record_audit_log(
        db,
        actor_id=reviewer.id,
        action="TIMESHEET_APPROVED",
        entity_type="timesheets",
        entity_id=sheet.id,
        ip_address=client_ip,
        payload_diff={
            "user_id": str(owner.id),
            "period_code": sheet.period_code,
            "total_hours": str(sheet.total_hours),
            "approved_at": now_utc.isoformat(),
            "event": "timesheet.approved",
        },
    )
    await db.commit()
    await db.refresh(sheet)

    await webhook_dispatcher.dispatch_event(
        db,
        event_type="timesheet.approved",
        event_data={
            "timesheet_id": str(sheet.id),
            "user_id": str(owner.id),
            "employee_code": owner.employee_code,
            "period_code": sheet.period_code,
            "week_start_date": sheet.week_start_date.isoformat(),
            "week_end_date": sheet.week_end_date.isoformat(),
            "total_hours": str(sheet.total_hours),
            "status": sheet.status,
            "approved_by": str(reviewer.id),
            "approved_at": now_utc.isoformat(),
        },
    )
    return await _build_grid_response(db, sheet, owner, settings_row)


async def request_timesheet_adjustment(
    db: AsyncSession,
    timesheet_id: uuid.UUID,
    payload: AdjustmentRequestInput,
    *,
    reviewer: User,
    client_ip: str | None = None,
) -> TimesheetGridResponse:
    """Require >=10-char comment, transition to ADJUSTMENT_REQUESTED, and unlock grid for employee edits."""
    try:
        cleaned_comment = validate_adjustment_comment(payload.comment)
    except DomainValidationError as exc:
        _raise_domain_http(exc)

    sheet, owner = await _load_timesheet_for_review(
        db, timesheet_id, reviewer=reviewer
    )
    settings_row = await _load_system_settings(db)

    sheet.status = "ADJUSTMENT_REQUESTED"
    sheet.adjustment_comment = cleaned_comment
    sheet.approved_by = None
    sheet.approved_at = None

    record_audit_log(
        db,
        actor_id=reviewer.id,
        action="TIMESHEET_ADJUSTMENT_REQUESTED",
        entity_type="timesheets",
        entity_id=sheet.id,
        ip_address=client_ip,
        payload_diff={
            "user_id": str(owner.id),
            "period_code": sheet.period_code,
            "adjustment_comment": cleaned_comment,
        },
    )
    await db.commit()
    await db.refresh(sheet)

    await webhook_dispatcher.dispatch_event(
        db,
        event_type="timesheet.adjustment_requested",
        event_data={
            "timesheet_id": str(sheet.id),
            "user_id": str(owner.id),
            "employee_code": owner.employee_code,
            "period_code": sheet.period_code,
            "week_start_date": sheet.week_start_date.isoformat(),
            "week_end_date": sheet.week_end_date.isoformat(),
            "total_hours": str(sheet.total_hours),
            "status": sheet.status,
            "adjustment_comment": cleaned_comment,
            "requested_by": str(reviewer.id),
        },
    )
    return await _build_grid_response(db, sheet, owner, settings_row)
