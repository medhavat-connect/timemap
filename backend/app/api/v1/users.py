"""User CRUD REST endpoints (/api/v1/users)."""

from __future__ import annotations

from typing import List
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user, require_any_permission, require_permission
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.user import UserCreateRequest, UserResponse, UserUpdateRequest
from app.services.audit_service import extract_client_ip
from app.services.user_service import (
    create_user_account,
    get_user_by_id,
    list_users,
    update_user_account,
)


router = APIRouter(prefix="/users", tags=["Users"])


@router.get(
    "",
    response_model=ApiResponse[List[UserResponse]],
    status_code=status.HTTP_200_OK,
    summary="List organization users with pagination and filtering",
)
async def read_users(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    is_active: bool | None = Query(default=None),
    role_id: uuid.UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    current_user: User = Depends(
        require_any_permission("users:read", "users:manage")
    ),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[List[UserResponse]]:
    items, total = await list_users(
        db,
        current_user=current_user,
        page=page,
        per_page=per_page,
        is_active=is_active,
        role_id=role_id,
        search=search,
    )
    return ApiResponse(
        data=items,
        meta={"page": page, "per_page": per_page, "total": total},
    )


@router.get(
    "/{user_id}",
    response_model=ApiResponse[UserResponse],
    status_code=status.HTTP_200_OK,
    summary="Get user details by ID",
)
async def read_user(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[UserResponse]:
    role_perms = set(current_user.role.permissions if current_user.role else [])
    can_view_others = (
        current_user.is_super_admin
        or "*" in role_perms
        or "users:read" in role_perms
        or "users:manage" in role_perms
    )
    if current_user.id != user_id and not can_view_others:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "FORBIDDEN_INSUFFICIENT_PERMISSIONS",
                "detail": "Insufficient permissions",
            },
        )
    user_resp = await get_user_by_id(db, user_id, current_user=current_user)
    return ApiResponse(data=user_resp)


@router.post(
    "",
    response_model=ApiResponse[UserResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new user account (enforces license max_users seat cap)",
)
async def create_user(
    payload: UserCreateRequest,
    request: Request,
    current_user: User = Depends(require_permission("users:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[UserResponse]:
    created = await create_user_account(
        db,
        payload,
        actor=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=created)


@router.patch(
    "/{user_id}",
    response_model=ApiResponse[UserResponse],
    status_code=status.HTTP_200_OK,
    summary="Update user profile, role, manager, password, or active status",
)
async def patch_user(
    user_id: uuid.UUID,
    payload: UserUpdateRequest,
    request: Request,
    current_user: User = Depends(require_permission("users:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[UserResponse]:
    updated = await update_user_account(
        db,
        user_id,
        payload,
        actor=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=updated)
