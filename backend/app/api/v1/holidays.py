"""Company Holiday Calendar CRUD REST endpoints (/api/v1/holidays)."""

from __future__ import annotations

from typing import Dict, List
import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_any_permission, require_permission
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.leave import HolidayCreateRequest, HolidayResponse
from app.services.audit_service import extract_client_ip
from app.services.leave_service import create_holiday, delete_holiday, list_holidays


router = APIRouter(prefix="/holidays", tags=["Holidays"])


@router.get(
    "",
    response_model=ApiResponse[List[HolidayResponse]],
    status_code=status.HTTP_200_OK,
    summary="List company holidays (optionally filtered by ?year=YYYY)",
)
async def read_holidays(
    year: int | None = Query(default=None, ge=2000, le=2100),
    _current_user: User = Depends(
        require_any_permission(
            "holidays:read",
            "holidays:manage",
            "leave:read",
            "timesheet:read",
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[List[HolidayResponse]]:
    items = await list_holidays(db, year=year)
    return ApiResponse(data=items, meta={"total": len(items)})


@router.post(
    "",
    response_model=ApiResponse[HolidayResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Add a company holiday to the calendar",
)
async def post_holiday(
    payload: HolidayCreateRequest,
    request: Request,
    current_user: User = Depends(require_permission("holidays:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[HolidayResponse]:
    created = await create_holiday(
        db,
        payload,
        actor=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=created)


@router.delete(
    "/{holiday_id}",
    response_model=ApiResponse[Dict[str, object]],
    status_code=status.HTTP_200_OK,
    summary="Delete a company holiday from the calendar",
)
async def remove_holiday(
    holiday_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_permission("holidays:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[Dict[str, object]]:
    result = await delete_holiday(
        db,
        holiday_id,
        actor=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=result)
