"""Projects and Project Assignments business service."""

from __future__ import annotations

from typing import Dict, List
import uuid

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import Project, ProjectAssignment
from app.models.user import User
from app.schemas.project import (
    ProjectAssignmentRequest,
    ProjectAssignmentResponse,
    ProjectCreateRequest,
    ProjectResponse,
    ProjectUpdateRequest,
)
from app.services.audit_service import record_audit_log


async def list_projects(
    db: AsyncSession,
    *,
    current_user: User,
    assigned_only: bool = False,
    status_filter: str | None = None,
) -> List[ProjectResponse]:
    """List projects (optionally filtered to those assigned to current_user or by status)."""
    stmt = select(Project).order_by(Project.code.asc())
    if assigned_only:
        stmt = stmt.join(
            ProjectAssignment, ProjectAssignment.project_id == Project.id
        ).where(ProjectAssignment.user_id == current_user.id)
    if status_filter:
        stmt = stmt.where(Project.status == status_filter.upper())

    rows = (await db.execute(stmt)).scalars().all()
    return [ProjectResponse.model_validate(p) for p in rows]


async def create_project(
    db: AsyncSession,
    payload: ProjectCreateRequest,
    *,
    actor: User,
    client_ip: str | None = None,
) -> ProjectResponse:
    """Create a new billable or internal project."""
    dup = (
        await db.execute(
            select(Project.id).where(func.upper(Project.code) == payload.code.upper())
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "PROJECT_CODE_EXISTS",
                "detail": f"A project with code '{payload.code}' already exists.",
            },
        )

    project = Project(
        code=payload.code.upper(),
        name=payload.name,
        client_name=payload.client_name,
        is_billable=payload.is_billable,
        status=payload.status,
    )
    db.add(project)
    await db.flush()

    record_audit_log(
        db,
        actor_id=actor.id,
        action="PROJECT_CREATED",
        entity_type="projects",
        entity_id=project.id,
        ip_address=client_ip,
        payload_diff={
            "code": project.code,
            "name": project.name,
            "client_name": project.client_name,
            "is_billable": project.is_billable,
            "status": project.status,
        },
    )
    await db.commit()
    await db.refresh(project)
    return ProjectResponse.model_validate(project)


async def update_project(
    db: AsyncSession,
    project_id: uuid.UUID,
    payload: ProjectUpdateRequest,
    *,
    actor: User,
    client_ip: str | None = None,
) -> ProjectResponse:
    """Update project attributes or archive/activate a project."""
    project = (
        await db.execute(select(Project).where(Project.id == project_id))
    ).scalar_one_or_none()
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PROJECT_NOT_FOUND", "detail": "Project not found."},
        )

    diff: Dict[str, object] = {}
    fields_set = payload.model_fields_set

    if "code" in fields_set and payload.code is not None:
        new_code = payload.code.upper()
        if new_code != project.code:
            dup = (
                await db.execute(
                    select(Project.id).where(
                        func.upper(Project.code) == new_code,
                        Project.id != project.id,
                    )
                )
            ).scalar_one_or_none()
            if dup is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "code": "PROJECT_CODE_EXISTS",
                        "detail": f"A project with code '{new_code}' already exists.",
                    },
                )
            diff["code"] = {"old": project.code, "new": new_code}
            project.code = new_code

    for attr in ("name", "client_name", "is_billable", "status"):
        if attr in fields_set:
            new_val = getattr(payload, attr)
            if attr != "client_name" and new_val is None:
                continue
            old_val = getattr(project, attr)
            if new_val != old_val:
                diff[attr] = {"old": old_val, "new": new_val}
                setattr(project, attr, new_val)

    if diff:
        record_audit_log(
            db,
            actor_id=actor.id,
            action="PROJECT_UPDATED",
            entity_type="projects",
            entity_id=project.id,
            ip_address=client_ip,
            payload_diff=diff,
        )
        await db.commit()
        await db.refresh(project)

    return ProjectResponse.model_validate(project)


async def get_project_assignments(
    db: AsyncSession, project_id: uuid.UUID
) -> ProjectAssignmentResponse:
    """Return user IDs assigned to a project."""
    project = (
        await db.execute(select(Project.id).where(Project.id == project_id))
    ).scalar_one_or_none()
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PROJECT_NOT_FOUND", "detail": "Project not found."},
        )

    rows = (
        await db.execute(
            select(ProjectAssignment.user_id).where(
                ProjectAssignment.project_id == project_id
            )
        )
    ).scalars().all()
    return ProjectAssignmentResponse(
        project_id=project_id, assigned_user_ids=list(rows)
    )


async def assign_users_to_project(
    db: AsyncSession,
    project_id: uuid.UUID,
    payload: ProjectAssignmentRequest,
    *,
    actor: User,
    client_ip: str | None = None,
) -> ProjectAssignmentResponse:
    """Idempotently assign one or more users to a project."""
    project = (
        await db.execute(select(Project).where(Project.id == project_id))
    ).scalar_one_or_none()
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PROJECT_NOT_FOUND", "detail": "Project not found."},
        )

    unique_user_ids = list(dict.fromkeys(payload.user_ids))
    found_users = (
        await db.execute(select(User.id).where(User.id.in_(unique_user_ids)))
    ).scalars().all()
    missing_ids = set(unique_user_ids) - set(found_users)
    if missing_ids:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "USER_NOT_FOUND",
                "detail": f"Users not found: {', '.join(str(u) for u in missing_ids)}.",
            },
        )

    existing_assigned = set(
        (
            await db.execute(
                select(ProjectAssignment.user_id).where(
                    ProjectAssignment.project_id == project_id
                )
            )
        )
        .scalars()
        .all()
    )

    newly_added: List[str] = []
    for uid in unique_user_ids:
        if uid not in existing_assigned:
            db.add(ProjectAssignment(user_id=uid, project_id=project_id))
            existing_assigned.add(uid)
            newly_added.append(str(uid))

    if newly_added:
        record_audit_log(
            db,
            actor_id=actor.id,
            action="PROJECT_USERS_ASSIGNED",
            entity_type="projects",
            entity_id=project_id,
            ip_address=client_ip,
            payload_diff={"added_user_ids": newly_added},
        )
        await db.commit()

    return ProjectAssignmentResponse(
        project_id=project_id,
        assigned_user_ids=list(existing_assigned),
    )


async def unassign_user_from_project(
    db: AsyncSession,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    actor: User,
    client_ip: str | None = None,
) -> ProjectAssignmentResponse:
    """Remove a user's assignment from a project."""
    project = (
        await db.execute(select(Project.id).where(Project.id == project_id))
    ).scalar_one_or_none()
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PROJECT_NOT_FOUND", "detail": "Project not found."},
        )

    res = await db.execute(
        delete(ProjectAssignment).where(
            ProjectAssignment.project_id == project_id,
            ProjectAssignment.user_id == user_id,
        )
    )
    if res.rowcount:
        record_audit_log(
            db,
            actor_id=actor.id,
            action="PROJECT_USER_UNASSIGNED",
            entity_type="projects",
            entity_id=project_id,
            ip_address=client_ip,
            payload_diff={"removed_user_id": str(user_id)},
        )
        await db.commit()

    return await get_project_assignments(db, project_id)
