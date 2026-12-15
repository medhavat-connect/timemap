"""Weekly & Fortnightly Timesheet Grid REST endpoints (/api/v1/timesheets)."""

from __future__ import annotations

from datetime import date
from typing import List, Union
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.api_key_auth import verify_api_key_and_scope
from app.core.deps import bearer_scheme, get_current_user, require_any_permission, require_permission
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.integration import ExportedTimesheetItem
from app.schemas.timesheet import TimesheetDraftSaveRequest, TimesheetGridResponse
from app.services.audit_service import extract_client_ip
from app.services.integration_service import export_timesheets_for_integration
from app.services.timesheet_service import (
    get_or_initialize_timesheet,
    get_timesheet_detail,
    save_timesheet_draft,
    submit_timesheet_for_approval,
)


router = APIRouter(prefix="/timesheets", tags=["Timesheets"])


@router.get(
    "",
    response_model=ApiResponse[Union[TimesheetGridResponse, List[ExportedTimesheetItem]]],
    status_code=status.HTTP_200_OK,
    summary="Fetch weekly timesheet grid (Bearer JWT) OR export timesheets for payroll (X-API-Key `timesheets:read`)",
)
async def read_or_init_timesheet(
    week_start: date | None = Query(
        default=None, description="ISO date (YYYY-MM-DD); normalized to week's Monday"
    ),
    ts_status: str | None = Query(
        default=None, alias="status", description="Filter status when exporting via X-API-Key (e.g. APPROVED)"
    ),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    employee_code: str | None = Query(default=None),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[Union[TimesheetGridResponse, List[ExportedTimesheetItem]]]:
    if x_api_key is not None:
        await verify_api_key_and_scope(db, x_api_key, "timesheets:read")
        exported = await export_timesheets_for_integration(
            db,
            status_filter=ts_status or "APPROVED",
            from_date=from_date or week_start,
            to_date=to_date,
            employee_code=employee_code,
        )
        return ApiResponse(data=exported, meta={"total": len(exported)})

    current_user = await get_current_user(credentials=credentials, db=db)
    role_perms = set(current_user.role.permissions if current_user.role else [])
    if (
        not current_user.is_super_admin
        and "*" not in role_perms
        and not role_perms.intersection({"timesheet:read", "timesheet:create"})
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "FORBIDDEN_INSUFFICIENT_PERMISSIONS",
                "detail": "Insufficient permissions",
            },
        )
    grid = await get_or_initialize_timesheet(
        db, current_user=current_user, week_start=week_start
    )
    return ApiResponse(data=grid)


@router.get(
    "/{timesheet_id}",
    response_model=ApiResponse[TimesheetGridResponse],
    status_code=status.HTTP_200_OK,
    summary="View full timesheet detail by ID (owner, direct manager, or admin)",
)
async def read_timesheet_by_id(
    timesheet_id: uuid.UUID,
    current_user: User = Depends(
        require_any_permission("timesheet:read", "timesheet:approve")
    ),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[TimesheetGridResponse]:
    grid = await get_timesheet_detail(
        db, timesheet_id, current_user=current_user
    )
    return ApiResponse(data=grid)


@router.put(
    "/{timesheet_id}/draft",
    response_model=ApiResponse[TimesheetGridResponse],
    status_code=status.HTTP_200_OK,
    summary="Validate and save timesheet hours matrix + optional notes (locked when PENDING or APPROVED)",
)
async def put_timesheet_draft(
    timesheet_id: uuid.UUID,
    payload: TimesheetDraftSaveRequest,
    request: Request,
    current_user: User = Depends(require_permission("timesheet:create")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[TimesheetGridResponse]:
    updated = await save_timesheet_draft(
        db,
        timesheet_id,
        payload,
        current_user=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=updated)


@router.post(
    "/{timesheet_id}/submit",
    response_model=ApiResponse[TimesheetGridResponse],
    status_code=status.HTTP_200_OK,
    summary="Validate business rules and transition timesheet to PENDING for manager approval",
)
async def post_timesheet_submit(
    timesheet_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_permission("timesheet:create")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[TimesheetGridResponse]:
    submitted = await submit_timesheet_for_approval(
        db,
        timesheet_id,
        current_user=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=submitted)
