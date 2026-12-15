"""Leave Balances & Leave Requests REST endpoints (/api/v1/leaves)."""

from __future__ import annotations

from typing import List, Literal
import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_any_permission, require_permission
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.leave import (
    LeaveBalanceResponse,
    LeaveBalanceUpdateRequest,
    LeaveRequestCreate,
    LeaveRequestResponse,
    LeaveRequestReviewInput,
)
from app.services.audit_service import extract_client_ip
from app.services.leave_service import (
    cancel_leave_request,
    get_user_leave_balance,
    list_leave_requests,
    review_leave_request,
    submit_leave_request,
    update_user_leave_balance,
)


router = APIRouter(prefix="/leaves", tags=["Leaves"])


@router.get(
    "/balances",
    response_model=ApiResponse[LeaveBalanceResponse],
    status_code=status.HTTP_200_OK,
    summary="Return Annual, Casual, and Sick leave balances for a user and year",
)
async def read_leave_balances(
    year: int | None = Query(default=None, ge=2000, le=2100),
    user_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(
        require_any_permission("leave:read", "leave:create", "leave:approve")
    ),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[LeaveBalanceResponse]:
    balance = await get_user_leave_balance(
        db, current_user=current_user, year=year, target_user_id=user_id
    )
    return ApiResponse(data=balance)


@router.patch(
    "/balances/{user_id}",
    response_model=ApiResponse[LeaveBalanceResponse],
    status_code=status.HTTP_200_OK,
    summary="Update a user's Annual, Casual, and Sick leave entitlements",
)
async def patch_leave_balances(
    user_id: uuid.UUID,
    payload: LeaveBalanceUpdateRequest,
    request: Request,
    current_user: User = Depends(require_permission("users:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[LeaveBalanceResponse]:
    updated = await update_user_leave_balance(
        db,
        user_id,
        payload,
        actor=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=updated)


@router.get(
    "/requests",
    response_model=ApiResponse[List[LeaveRequestResponse]],
    status_code=status.HTTP_200_OK,
    summary="List personal leave requests (or team/organization requests with ?scope=team)",
)
async def read_leave_requests(
    scope: Literal["mine", "team"] = Query(default="mine"),
    leave_status: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(
        require_any_permission("leave:read", "leave:approve")
    ),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[List[LeaveRequestResponse]]:
    items = await list_leave_requests(
        db,
        current_user=current_user,
        scope=scope,
        status_filter=leave_status,
    )
    return ApiResponse(data=items, meta={"total": len(items)})


@router.post(
    "/requests",
    response_model=ApiResponse[LeaveRequestResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Submit a leave request (excludes weekends & holidays, checks balance & date overlaps)",
)
async def post_leave_request(
    payload: LeaveRequestCreate,
    request: Request,
    current_user: User = Depends(require_permission("leave:create")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[LeaveRequestResponse]:
    created = await submit_leave_request(
        db,
        payload,
        current_user=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=created)


@router.patch(
    "/requests/{request_id}/review",
    response_model=ApiResponse[LeaveRequestResponse],
    status_code=status.HTTP_200_OK,
    summary="Approve (deducting leave balance) or reject a PENDING leave request",
)
async def patch_review_leave_request(
    request_id: uuid.UUID,
    payload: LeaveRequestReviewInput,
    request: Request,
    current_user: User = Depends(require_permission("leave:approve")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[LeaveRequestResponse]:
    reviewed = await review_leave_request(
        db,
        request_id,
        payload,
        reviewer=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=reviewed)


@router.post(
    "/requests/{request_id}/cancel",
    response_model=ApiResponse[LeaveRequestResponse],
    status_code=status.HTTP_200_OK,
    summary="Cancel a PENDING leave request (or future APPROVED leave, restoring balance)",
)
async def post_cancel_leave_request(
    request_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(
        require_any_permission("leave:create", "leave:approve")
    ),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[LeaveRequestResponse]:
    cancelled = await cancel_leave_request(
        db,
        request_id,
        actor=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=cancelled)
