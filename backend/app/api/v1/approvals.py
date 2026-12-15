"""Timesheet Approvals & Mandatory Adjustment Workflow REST endpoints (/api/v1/approvals)."""

from __future__ import annotations

from typing import List
import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_permission
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.timesheet import (
    AdjustmentRequestInput,
    PendingApprovalItem,
    TimesheetGridResponse,
)
from app.services.audit_service import extract_client_ip
from app.services.timesheet_service import (
    approve_timesheet,
    list_pending_approvals,
    request_timesheet_adjustment,
)


router = APIRouter(prefix="/approvals", tags=["Approvals"])


@router.get(
    "/pending",
    response_model=ApiResponse[List[PendingApprovalItem]],
    status_code=status.HTTP_200_OK,
    summary="List PENDING timesheet submissions awaiting manager/admin review",
)
async def get_pending_approvals(
    current_user: User = Depends(require_permission("timesheet:approve")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[List[PendingApprovalItem]]:
    items = await list_pending_approvals(db, reviewer=current_user)
    return ApiResponse(data=items, meta={"total": len(items)})


@router.post(
    "/{timesheet_id}/approve",
    response_model=ApiResponse[TimesheetGridResponse],
    status_code=status.HTTP_200_OK,
    summary="Approve a PENDING timesheet and lock it permanently as APPROVED",
)
async def post_approve_timesheet(
    timesheet_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_permission("timesheet:approve")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[TimesheetGridResponse]:
    approved = await approve_timesheet(
        db,
        timesheet_id,
        reviewer=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=approved)


@router.post(
    "/{timesheet_id}/request-adjustment",
    response_model=ApiResponse[TimesheetGridResponse],
    status_code=status.HTTP_200_OK,
    summary="Send timesheet back as ADJUSTMENT_REQUESTED with mandatory >=10-char comment",
)
async def post_request_adjustment(
    timesheet_id: uuid.UUID,
    payload: AdjustmentRequestInput,
    request: Request,
    current_user: User = Depends(require_permission("timesheet:approve")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[TimesheetGridResponse]:
    adjusted = await request_timesheet_adjustment(
        db,
        timesheet_id,
        payload,
        reviewer=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=adjusted)
