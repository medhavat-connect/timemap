"""Projects and Project Assignments REST endpoints (/api/v1/projects)."""

from __future__ import annotations

from typing import List
import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_any_permission, require_permission
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.project import (
    ProjectAssignmentRequest,
    ProjectAssignmentResponse,
    ProjectCreateRequest,
    ProjectResponse,
    ProjectUpdateRequest,
)
from app.services.audit_service import extract_client_ip
from app.services.project_service import (
    assign_users_to_project,
    create_project,
    get_project_assignments,
    list_projects,
    unassign_user_from_project,
    update_project,
)


router = APIRouter(prefix="/projects", tags=["Projects"])


@router.get(
    "",
    response_model=ApiResponse[List[ProjectResponse]],
    status_code=status.HTTP_200_OK,
    summary="List projects (supports ?assigned_only=true and ?status=ACTIVE|ARCHIVED)",
)
async def read_projects(
    assigned_only: bool = Query(default=False),
    project_status: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(
        require_any_permission("projects:read", "projects:manage")
    ),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[List[ProjectResponse]]:
    items = await list_projects(
        db,
        current_user=current_user,
        assigned_only=assigned_only,
        status_filter=project_status,
    )
    return ApiResponse(data=items, meta={"total": len(items)})


@router.post(
    "",
    response_model=ApiResponse[ProjectResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new project",
)
async def create_project_endpoint(
    payload: ProjectCreateRequest,
    request: Request,
    current_user: User = Depends(require_permission("projects:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[ProjectResponse]:
    created = await create_project(
        db,
        payload,
        actor=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=created)


@router.patch(
    "/{project_id}",
    response_model=ApiResponse[ProjectResponse],
    status_code=status.HTTP_200_OK,
    summary="Update project details or status",
)
async def patch_project_endpoint(
    project_id: uuid.UUID,
    payload: ProjectUpdateRequest,
    request: Request,
    current_user: User = Depends(require_permission("projects:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[ProjectResponse]:
    updated = await update_project(
        db,
        project_id,
        payload,
        actor=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=updated)


@router.get(
    "/{project_id}/assignments",
    response_model=ApiResponse[ProjectAssignmentResponse],
    status_code=status.HTTP_200_OK,
    summary="Get user IDs assigned to a project",
)
async def read_project_assignments(
    project_id: uuid.UUID,
    _current_user: User = Depends(
        require_any_permission("projects:read", "projects:manage")
    ),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[ProjectAssignmentResponse]:
    data = await get_project_assignments(db, project_id)
    return ApiResponse(data=data)


@router.post(
    "/{project_id}/assignments",
    response_model=ApiResponse[ProjectAssignmentResponse],
    status_code=status.HTTP_200_OK,
    summary="Assign one or more users to a project",
)
async def assign_project_users_endpoint(
    project_id: uuid.UUID,
    payload: ProjectAssignmentRequest,
    request: Request,
    current_user: User = Depends(require_permission("projects:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[ProjectAssignmentResponse]:
    data = await assign_users_to_project(
        db,
        project_id,
        payload,
        actor=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=data)


@router.delete(
    "/{project_id}/assignments/{user_id}",
    response_model=ApiResponse[ProjectAssignmentResponse],
    status_code=status.HTTP_200_OK,
    summary="Unassign a user from a project",
)
async def unassign_project_user_endpoint(
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_permission("projects:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[ProjectAssignmentResponse]:
    data = await unassign_user_from_project(
        db,
        project_id,
        user_id,
        actor=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=data)
