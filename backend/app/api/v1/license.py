"""Subscription License Inspection & Renewal REST endpoints (/api/v1/license)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_any_permission, require_permission
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.integration import LicenseActivateRequest, LicenseDetailResponse
from app.services.audit_service import extract_client_ip
from app.services.integration_service import (
    activate_renewed_license,
    get_active_license_detail,
)


router = APIRouter(prefix="/license", tags=["Setup & Licensing"])


@router.get(
    "",
    response_model=ApiResponse[LicenseDetailResponse],
    status_code=status.HTTP_200_OK,
    summary="View active Medhavat subscription license details, seat usage, and expiry",
)
async def read_license(
    _current_user: User = Depends(
        require_any_permission("license:read", "license:manage")
    ),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[LicenseDetailResponse]:
    detail = await get_active_license_detail(db)
    return ApiResponse(data=detail)


@router.post(
    "/activate",
    response_model=ApiResponse[LicenseDetailResponse],
    status_code=status.HTTP_200_OK,
    summary="Activate a renewed or upgraded Medhavat subscription license key",
)
async def post_activate_license(
    payload: LicenseActivateRequest,
    request: Request,
    current_user: User = Depends(require_permission("license:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[LicenseDetailResponse]:
    detail = await activate_renewed_license(
        db,
        payload,
        actor=current_user,
        request_host=request.headers.get("host"),
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=detail)
