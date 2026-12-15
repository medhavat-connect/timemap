"""Dynamic RBAC Roles & Permissions REST endpoints (/api/v1/roles)."""

from __future__ import annotations

from typing import List
import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_any_permission, require_permission
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.role import (
    ALL_ASSIGNABLE_PERMISSIONS,
    PermissionCatalogResponse,
    RoleCreateRequest,
    RoleResponse,
    RoleUpdateRequest,
)
from app.services.audit_service import extract_client_ip
from app.services.rbac_service import (
    create_dynamic_role,
    list_roles,
    update_dynamic_role,
)


router = APIRouter(prefix="/roles", tags=["RBAC Roles"])


@router.get(
    "/permissions",
    response_model=ApiResponse[PermissionCatalogResponse],
    status_code=status.HTTP_200_OK,
    summary="List all assignable permission keys for the Role-Permission Matrix",
)
async def get_permission_catalog(
    _current_user: User = Depends(
        require_any_permission("roles:read", "roles:manage", "users:manage")
    ),
) -> ApiResponse[PermissionCatalogResponse]:
    return ApiResponse(
        data=PermissionCatalogResponse(permissions=ALL_ASSIGNABLE_PERMISSIONS)
    )


@router.get(
    "",
    response_model=ApiResponse[List[RoleResponse]],
    status_code=status.HTTP_200_OK,
    summary="List all system and custom RBAC roles",
)
async def read_roles(
    current_user: User = Depends(
        require_any_permission("roles:read", "roles:manage", "users:manage")
    ),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[List[RoleResponse]]:
    roles = await list_roles(db, current_user=current_user)
    return ApiResponse(data=roles, meta={"total": len(roles)})


@router.post(
    "",
    response_model=ApiResponse[RoleResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new dynamic RBAC role with custom permission array",
)
async def create_role(
    payload: RoleCreateRequest,
    request: Request,
    current_user: User = Depends(require_permission("roles:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[RoleResponse]:
    created = await create_dynamic_role(
        db,
        payload,
        actor=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=created)


@router.patch(
    "/{role_id}",
    response_model=ApiResponse[RoleResponse],
    status_code=status.HTTP_200_OK,
    summary="Update a role's name, description, or permission array",
)
async def patch_role(
    role_id: uuid.UUID,
    payload: RoleUpdateRequest,
    request: Request,
    current_user: User = Depends(require_permission("roles:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[RoleResponse]:
    updated = await update_dynamic_role(
        db,
        role_id,
        payload,
        actor=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=updated)
