"""Configurable System Settings REST endpoints (/api/v1/settings)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user, require_permission
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.settings import SystemSettingsResponse, SystemSettingsUpdateRequest
from app.services.audit_service import extract_client_ip
from app.services.settings_service import read_system_settings, update_system_settings


router = APIRouter(prefix="/settings", tags=["System Settings"])


@router.get(
    "",
    response_model=ApiResponse[SystemSettingsResponse],
    status_code=status.HTTP_200_OK,
    summary="Read organization timesheet cycle, daily/weekly hour targets, overtime, and deadline settings",
)
async def get_settings_endpoint(
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[SystemSettingsResponse]:
    settings_data = await read_system_settings(db)
    return ApiResponse(data=settings_data)


@router.patch(
    "",
    response_model=ApiResponse[SystemSettingsResponse],
    status_code=status.HTTP_200_OK,
    summary="Update configurable daily/weekly hours, overtime, deadline, and weekly/fortnightly cycle",
)
async def patch_settings_endpoint(
    payload: SystemSettingsUpdateRequest,
    request: Request,
    current_user: User = Depends(require_permission("settings:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[SystemSettingsResponse]:
    updated = await update_system_settings(
        db,
        payload,
        actor=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=updated)
