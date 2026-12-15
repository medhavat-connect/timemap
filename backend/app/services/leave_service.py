"""Leave Balances, Leave Requests, and Company Holidays business service."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, List, NoReturn, Set
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.domain_validation import (
    DomainValidationError,
    calculate_working_leave_days,
    validate_leave_balance_and_overlap,
)
from app.models.leave import Holiday, LeaveBalance, LeaveRequest
from app.models.timesheet import Timesheet, TimesheetEntry
from app.models.user import User
from app.schemas.leave import (
    HolidayCreateRequest,
    HolidayResponse,
    LeaveBalanceResponse,
    LeaveBalanceUpdateRequest,
    LeaveRequestCreate,
    LeaveRequestResponse,
    LeaveRequestReviewInput,
)
from app.services.audit_service import record_audit_log
from app.services.webhook_service import webhook_dispatcher


LEAVE_TYPE_TO_COLUMN = {
    "ANNUAL": "annual_days",
    "CASUAL": "casual_days",
    "SICK": "sick_days",
}


def _raise_domain_http(exc: DomainValidationError) -> NoReturn:
    raise HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "detail": exc.message},
    ) from exc


def _has_org_wide_leave_scope(user: User) -> bool:
    role_perms = set(user.role.permissions if user.role else [])
    return user.is_super_admin or "*" in role_perms or "users:manage" in role_perms


def _serialize_balance(row: LeaveBalance) -> LeaveBalanceResponse:
    annual = Decimal(str(row.annual_days)).quantize(Decimal("0.1"))
    casual = Decimal(str(row.casual_days)).quantize(Decimal("0.1"))
    sick = Decimal(str(row.sick_days)).quantize(Decimal("0.1"))
    return LeaveBalanceResponse(
        id=row.id,
        user_id=row.user_id,
        year=row.year,
        annual_days=annual,
        casual_days=casual,
        sick_days=sick,
        total_days=(annual + casual + sick).quantize(Decimal("0.1")),
    )


async def get_or_create_leave_balance_row(
    db: AsyncSession, user_id: uuid.UUID, year: int
) -> LeaveBalance:
    row = (
        await db.execute(
            select(LeaveBalance).where(
                LeaveBalance.user_id == user_id,
                LeaveBalance.year == year,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = LeaveBalance(
            user_id=user_id,
            year=year,
            annual_days=Decimal("0.0"),
            casual_days=Decimal("0.0"),
            sick_days=Decimal("0.0"),
        )
        db.add(row)
        await db.flush()
    return row


async def get_user_leave_balance(
    db: AsyncSession,
    *,
    current_user: User,
    year: int | None = None,
    target_user_id: uuid.UUID | None = None,
) -> LeaveBalanceResponse:
    """Return Annual, Casual, and Sick leave balances for a user and year."""
    resolved_year = year or datetime.now(timezone.utc).year
    resolved_uid = target_user_id or current_user.id

    if resolved_uid != current_user.id:
        role_perms = set(current_user.role.permissions if current_user.role else [])
        is_admin = _has_org_wide_leave_scope(current_user)
        target_user = (
            await db.execute(select(User).where(User.id == resolved_uid))
        ).scalar_one_or_none()
        if target_user is None or (
            target_user.is_super_admin and not current_user.is_super_admin
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "USER_NOT_FOUND", "detail": "User not found."},
            )
        is_direct_manager = (
            "leave:approve" in role_perms
            and target_user.manager_id == current_user.id
        )
        if not (is_admin or is_direct_manager):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "FORBIDDEN_INSUFFICIENT_PERMISSIONS",
                    "detail": "Insufficient permissions",
                },
            )

    row = await get_or_create_leave_balance_row(db, resolved_uid, resolved_year)
    await db.commit()
    await db.refresh(row)
    return _serialize_balance(row)


async def update_user_leave_balance(
    db: AsyncSession,
    user_id: uuid.UUID,
    payload: LeaveBalanceUpdateRequest,
    *,
    actor: User,
    client_ip: str | None = None,
) -> LeaveBalanceResponse:
    """Admin endpoint to set/update Annual, Casual, and Sick leave entitlements."""
    target_user = (
        await db.execute(select(User).where(User.id == user_id))
    ).scalar_one_or_none()
    if target_user is None or (
        target_user.is_super_admin and not actor.is_super_admin
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "detail": "User not found."},
        )

    row = await get_or_create_leave_balance_row(db, user_id, payload.year)
    diff: Dict[str, object] = {"year": payload.year}

    for attr in ("annual_days", "casual_days", "sick_days"):
        if attr in payload.model_fields_set:
            new_val = getattr(payload, attr)
            if new_val is not None:
                old_val = Decimal(str(getattr(row, attr))).quantize(Decimal("0.1"))
                quant_new = new_val.quantize(Decimal("0.1"))
                if quant_new != old_val:
                    diff[attr] = {"old": str(old_val), "new": str(quant_new)}
                    setattr(row, attr, quant_new)

    record_audit_log(
        db,
        actor_id=actor.id,
        action="LEAVE_BALANCE_UPDATED",
        entity_type="leave_balances",
        entity_id=row.id,
        ip_address=client_ip,
        payload_diff=diff,
    )
    await db.commit()
    await db.refresh(row)
    return _serialize_balance(row)


async def _get_non_optional_holidays_in_range(
    db: AsyncSession, start_date: date, end_date: date
) -> Set[date]:
    rows = (
        await db.execute(
            select(Holiday.holiday_date).where(
                Holiday.holiday_date >= start_date,
                Holiday.holiday_date <= end_date,
                Holiday.is_optional.is_(False),
            )
        )
    ).scalars().all()
    return set(rows)


async def _ensure_no_locked_timesheet_hours_on_leave_dates(
    db: AsyncSession,
    user_id: uuid.UUID,
    start_date: date,
    end_date: date,
    holiday_dates: Set[date],
) -> None:
    """Prevent leave submission/approval on working days where hours are already logged on a PENDING/APPROVED timesheet."""
    working_dates = [
        start_date + timedelta(days=offset)
        for offset in range((end_date - start_date).days + 1)
        if (start_date + timedelta(days=offset)).weekday() < 5
        and (start_date + timedelta(days=offset)) not in holiday_dates
    ]
    if not working_dates:
        return

    conflict_entry = (
        await db.execute(
            select(TimesheetEntry.work_date)
            .join(Timesheet, Timesheet.id == TimesheetEntry.timesheet_id)
            .where(
                Timesheet.user_id == user_id,
                Timesheet.status.in_(["PENDING", "APPROVED"]),
                TimesheetEntry.work_date.in_(working_dates),
                TimesheetEntry.hours > Decimal("0.00"),
            )
            .limit(1)
        )
    ).scalar_one_or_none()

    if conflict_entry is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "LEAVE_CONFLICTS_WITH_LOCKED_TIMESHEET",
                "detail": (
                    f"Hours are already logged on a PENDING or APPROVED timesheet for "
                    f"{conflict_entry.isoformat()}."
                ),
            },
        )


async def list_leave_requests(
    db: AsyncSession,
    *,
    current_user: User,
    scope: str = "mine",
    status_filter: str | None = None,
) -> List[LeaveRequestResponse]:
    """List leave requests (`scope=mine` for personal requests, `scope=team` for approvers/admins)."""
    stmt = (
        select(LeaveRequest, User.full_name)
        .join(User, User.id == LeaveRequest.user_id)
        .order_by(LeaveRequest.start_date.desc())
    )

    if scope == "team":
        role_perms = set(current_user.role.permissions if current_user.role else [])
        can_approve = (
            current_user.is_super_admin
            or "*" in role_perms
            or "leave:approve" in role_perms
        )
        if not can_approve:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "FORBIDDEN_INSUFFICIENT_PERMISSIONS",
                    "detail": "Insufficient permissions",
                },
            )
        if not _has_org_wide_leave_scope(current_user):
            stmt = stmt.where(User.manager_id == current_user.id)
    else:
        stmt = stmt.where(LeaveRequest.user_id == current_user.id)

    if status_filter:
        stmt = stmt.where(LeaveRequest.status == status_filter.upper())

    rows = (await db.execute(stmt)).all()
    return [
        LeaveRequestResponse(
            id=req.id,
            user_id=req.user_id,
            employee_name=emp_name,
            leave_type=req.leave_type,
            start_date=req.start_date,
            end_date=req.end_date,
            total_days=Decimal(str(req.total_days)).quantize(Decimal("0.1")),
            reason=req.reason,
            status=req.status,
            reviewed_by=req.reviewed_by,
        )
        for req, emp_name in rows
    ]


async def submit_leave_request(
    db: AsyncSession,
    payload: LeaveRequestCreate,
    *,
    current_user: User,
    client_ip: str | None = None,
) -> LeaveRequestResponse:
    """Calculate working leave days excluding weekends & holidays, check overlaps/balances, and create PENDING request."""
    holiday_dates = await _get_non_optional_holidays_in_range(
        db, payload.start_date, payload.end_date
    )

    try:
        working_days = calculate_working_leave_days(
            payload.start_date, payload.end_date, holiday_dates
        )
    except DomainValidationError as exc:
        _raise_domain_http(exc)

    # Check overlapping PENDING or APPROVED leave requests for this user
    overlap_exists = (
        await db.execute(
            select(LeaveRequest.id)
            .where(
                LeaveRequest.user_id == current_user.id,
                LeaveRequest.status.in_(["PENDING", "APPROVED"]),
                LeaveRequest.start_date <= payload.end_date,
                LeaveRequest.end_date >= payload.start_date,
            )
            .limit(1)
        )
    ).scalar_one_or_none() is not None

    balance_row = await get_or_create_leave_balance_row(
        db, current_user.id, payload.start_date.year
    )
    col_attr = LEAVE_TYPE_TO_COLUMN[payload.leave_type]
    current_balance = Decimal(str(getattr(balance_row, col_attr))).quantize(
        Decimal("0.1")
    )

    # Subtract already-pending requests of the same leave_type and year so concurrent pending requests cannot exceed balance
    pending_committed_raw = (
        await db.execute(
            select(func.coalesce(func.sum(LeaveRequest.total_days), 0)).where(
                LeaveRequest.user_id == current_user.id,
                LeaveRequest.leave_type == payload.leave_type,
                LeaveRequest.status == "PENDING",
                LeaveRequest.start_date >= date(payload.start_date.year, 1, 1),
                LeaveRequest.start_date <= date(payload.start_date.year, 12, 31),
            )
        )
    ).scalar_one()
    pending_committed = Decimal(str(pending_committed_raw)).quantize(Decimal("0.1"))
    effective_available = max(
        Decimal("0.0"), current_balance - pending_committed
    )

    try:
        validate_leave_balance_and_overlap(
            total_days=working_days,
            available_balance=effective_available,
            leave_type=payload.leave_type,
            has_overlap=overlap_exists,
        )
    except DomainValidationError as exc:
        _raise_domain_http(exc)

    await _ensure_no_locked_timesheet_hours_on_leave_dates(
        db, current_user.id, payload.start_date, payload.end_date, holiday_dates
    )

    new_req = LeaveRequest(
        user_id=current_user.id,
        leave_type=payload.leave_type,
        start_date=payload.start_date,
        end_date=payload.end_date,
        total_days=working_days,
        reason=payload.reason,
        status="PENDING",
        reviewed_by=None,
    )
    db.add(new_req)
    await db.flush()

    record_audit_log(
        db,
        actor_id=current_user.id,
        action="LEAVE_REQUEST_SUBMITTED",
        entity_type="leave_requests",
        entity_id=new_req.id,
        ip_address=client_ip,
        payload_diff={
            "leave_type": new_req.leave_type,
            "start_date": new_req.start_date.isoformat(),
            "end_date": new_req.end_date.isoformat(),
            "total_days": str(new_req.total_days),
        },
    )
    await db.commit()
    await db.refresh(new_req)

    return LeaveRequestResponse(
        id=new_req.id,
        user_id=new_req.user_id,
        employee_name=current_user.full_name,
        leave_type=new_req.leave_type,
        start_date=new_req.start_date,
        end_date=new_req.end_date,
        total_days=Decimal(str(new_req.total_days)).quantize(Decimal("0.1")),
        reason=new_req.reason,
        status=new_req.status,
        reviewed_by=new_req.reviewed_by,
    )


async def review_leave_request(
    db: AsyncSession,
    request_id: uuid.UUID,
    payload: LeaveRequestReviewInput,
    *,
    reviewer: User,
    client_ip: str | None = None,
) -> LeaveRequestResponse:
    """Approve (deducting balance) or reject a PENDING leave request."""
    leave_req = (
        await db.execute(select(LeaveRequest).where(LeaveRequest.id == request_id))
    ).scalar_one_or_none()
    if leave_req is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "LEAVE_REQUEST_NOT_FOUND", "detail": "Leave request not found."},
        )

    requester = (
        await db.execute(select(User).where(User.id == leave_req.user_id))
    ).scalar_one()

    org_wide = _has_org_wide_leave_scope(reviewer)
    if not org_wide:
        if requester.id == reviewer.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "APPROVAL_SELF_REVIEW_FORBIDDEN",
                    "detail": "Managers cannot review their own leave requests.",
                },
            )
        if requester.manager_id != reviewer.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "APPROVAL_NOT_DIRECT_REPORT",
                    "detail": "You can only review leave requests for your direct reports.",
                },
            )

    if leave_req.status != "PENDING":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "LEAVE_INVALID_STATUS",
                "detail": f"Only PENDING leave requests can be reviewed (current status: {leave_req.status}).",
            },
        )

    if payload.status == "APPROVED":
        holiday_dates = await _get_non_optional_holidays_in_range(
            db, leave_req.start_date, leave_req.end_date
        )
        await _ensure_no_locked_timesheet_hours_on_leave_dates(
            db, requester.id, leave_req.start_date, leave_req.end_date, holiday_dates
        )

        balance_row = await get_or_create_leave_balance_row(
            db, requester.id, leave_req.start_date.year
        )
        col_attr = LEAVE_TYPE_TO_COLUMN[leave_req.leave_type]
        available = Decimal(str(getattr(balance_row, col_attr))).quantize(
            Decimal("0.1")
        )
        req_days = Decimal(str(leave_req.total_days)).quantize(Decimal("0.1"))
        try:
            validate_leave_balance_and_overlap(
                total_days=req_days,
                available_balance=available,
                leave_type=leave_req.leave_type,
                has_overlap=False,
            )
        except DomainValidationError as exc:
            _raise_domain_http(exc)

        setattr(balance_row, col_attr, (available - req_days).quantize(Decimal("0.1")))

    leave_req.status = payload.status
    leave_req.reviewed_by = reviewer.id

    action_name = (
        "LEAVE_APPROVED" if payload.status == "APPROVED" else "LEAVE_REJECTED"
    )
    record_audit_log(
        db,
        actor_id=reviewer.id,
        action=action_name,
        entity_type="leave_requests",
        entity_id=leave_req.id,
        ip_address=client_ip,
        payload_diff={
            "user_id": str(requester.id),
            "leave_type": leave_req.leave_type,
            "total_days": str(leave_req.total_days),
            "status": leave_req.status,
            **(
                {"event": "leave.approved"}
                if payload.status == "APPROVED"
                else {}
            ),
        },
    )
    await db.commit()
    await db.refresh(leave_req)

    if payload.status == "APPROVED":
        await webhook_dispatcher.dispatch_event(
            db,
            event_type="leave.approved",
            event_data={
                "leave_request_id": str(leave_req.id),
                "user_id": str(requester.id),
                "employee_code": requester.employee_code,
                "leave_type": leave_req.leave_type,
                "start_date": leave_req.start_date.isoformat(),
                "end_date": leave_req.end_date.isoformat(),
                "total_days": str(leave_req.total_days),
                "status": leave_req.status,
                "reviewed_by": str(reviewer.id),
            },
        )

    return LeaveRequestResponse(
        id=leave_req.id,
        user_id=leave_req.user_id,
        employee_name=requester.full_name,
        leave_type=leave_req.leave_type,
        start_date=leave_req.start_date,
        end_date=leave_req.end_date,
        total_days=Decimal(str(leave_req.total_days)).quantize(Decimal("0.1")),
        reason=leave_req.reason,
        status=leave_req.status,
        reviewed_by=leave_req.reviewed_by,
    )


async def cancel_leave_request(
    db: AsyncSession,
    request_id: uuid.UUID,
    *,
    actor: User,
    client_ip: str | None = None,
) -> LeaveRequestResponse:
    """Cancel a PENDING leave request (or future APPROVED leave, refunding deducted balance)."""
    leave_req = (
        await db.execute(select(LeaveRequest).where(LeaveRequest.id == request_id))
    ).scalar_one_or_none()
    if leave_req is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "LEAVE_REQUEST_NOT_FOUND", "detail": "Leave request not found."},
        )

    is_admin = _has_org_wide_leave_scope(actor)
    if leave_req.user_id != actor.id and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "LEAVE_NOT_OWNER",
                "detail": "You can only cancel your own leave request.",
            },
        )

    if leave_req.status in {"CANCELLED", "REJECTED"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "LEAVE_INVALID_STATUS",
                "detail": f"Cannot cancel a leave request in '{leave_req.status}' status.",
            },
        )

    today = datetime.now(timezone.utc).date()
    if leave_req.status == "APPROVED":
        if leave_req.start_date <= today and not is_admin:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "LEAVE_ALREADY_STARTED",
                    "detail": "Approved leave that has already commenced can only be cancelled by an administrator.",
                },
            )
        balance_row = await get_or_create_leave_balance_row(
            db, leave_req.user_id, leave_req.start_date.year
        )
        col_attr = LEAVE_TYPE_TO_COLUMN[leave_req.leave_type]
        current_bal = Decimal(str(getattr(balance_row, col_attr))).quantize(
            Decimal("0.1")
        )
        refund = Decimal(str(leave_req.total_days)).quantize(Decimal("0.1"))
        setattr(balance_row, col_attr, (current_bal + refund).quantize(Decimal("0.1")))

    previous_status = leave_req.status
    leave_req.status = "CANCELLED"

    record_audit_log(
        db,
        actor_id=actor.id,
        action="LEAVE_CANCELLED",
        entity_type="leave_requests",
        entity_id=leave_req.id,
        ip_address=client_ip,
        payload_diff={"previous_status": previous_status, "new_status": "CANCELLED"},
    )
    await db.commit()
    await db.refresh(leave_req)

    requester = (
        await db.execute(select(User).where(User.id == leave_req.user_id))
    ).scalar_one()
    return LeaveRequestResponse(
        id=leave_req.id,
        user_id=leave_req.user_id,
        employee_name=requester.full_name,
        leave_type=leave_req.leave_type,
        start_date=leave_req.start_date,
        end_date=leave_req.end_date,
        total_days=Decimal(str(leave_req.total_days)).quantize(Decimal("0.1")),
        reason=leave_req.reason,
        status=leave_req.status,
        reviewed_by=leave_req.reviewed_by,
    )


async def list_holidays(
    db: AsyncSession, *, year: int | None = None
) -> List[HolidayResponse]:
    """List scheduled company holidays ordered chronologically."""
    stmt = select(Holiday).order_by(Holiday.holiday_date.asc())
    if year is not None:
        stmt = stmt.where(
            Holiday.holiday_date >= date(year, 1, 1),
            Holiday.holiday_date <= date(year, 12, 31),
        )
    rows = (await db.execute(stmt)).scalars().all()
    return [HolidayResponse.model_validate(h) for h in rows]


async def create_holiday(
    db: AsyncSession,
    payload: HolidayCreateRequest,
    *,
    actor: User,
    client_ip: str | None = None,
) -> HolidayResponse:
    """Create a company holiday (enforces unique holiday_date)."""
    dup = (
        await db.execute(
            select(Holiday.id).where(Holiday.holiday_date == payload.holiday_date)
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "HOLIDAY_DATE_EXISTS",
                "detail": f"A holiday is already scheduled on {payload.holiday_date.isoformat()}.",
            },
        )

    holiday = Holiday(
        holiday_date=payload.holiday_date,
        name=payload.name,
        is_optional=payload.is_optional,
    )
    db.add(holiday)
    await db.flush()

    record_audit_log(
        db,
        actor_id=actor.id,
        action="HOLIDAY_CREATED",
        entity_type="holidays",
        entity_id=holiday.id,
        ip_address=client_ip,
        payload_diff={
            "holiday_date": holiday.holiday_date.isoformat(),
            "name": holiday.name,
            "is_optional": holiday.is_optional,
        },
    )
    await db.commit()
    await db.refresh(holiday)
    return HolidayResponse.model_validate(holiday)


async def delete_holiday(
    db: AsyncSession,
    holiday_id: uuid.UUID,
    *,
    actor: User,
    client_ip: str | None = None,
) -> Dict[str, object]:
    """Delete a company holiday by ID."""
    holiday = (
        await db.execute(select(Holiday).where(Holiday.id == holiday_id))
    ).scalar_one_or_none()
    if holiday is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "HOLIDAY_NOT_FOUND", "detail": "Holiday not found."},
        )

    snapshot = {
        "holiday_date": holiday.holiday_date.isoformat(),
        "name": holiday.name,
        "is_optional": holiday.is_optional,
    }
    await db.delete(holiday)
    record_audit_log(
        db,
        actor_id=actor.id,
        action="HOLIDAY_DELETED",
        entity_type="holidays",
        entity_id=holiday_id,
        ip_address=client_ip,
        payload_diff=snapshot,
    )
    await db.commit()
    return {"deleted": True, "id": str(holiday_id)}
