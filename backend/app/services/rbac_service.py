"""Default RBAC Role Seeding and Dynamic Role CRUD Service."""

from __future__ import annotations

from typing import Dict, List
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import Role, User
from app.schemas.role import (
    ALL_ASSIGNABLE_PERMISSIONS,
    RoleCreateRequest,
    RoleResponse,
    RoleUpdateRequest,
)
from app.services.audit_service import record_audit_log


SUPER_ADMIN_ROLE_NAME = "Super Admin"
CLIENT_ADMIN_ROLE_NAME = "Client Admin"
MANAGER_ROLE_NAME = "Manager"
EMPLOYEE_ROLE_NAME = "Employee"

LEGACY_ROLE_NAME_ALIASES: Dict[str, str] = {
    "SUPER_ADMIN": SUPER_ADMIN_ROLE_NAME,
    "ADMIN": CLIENT_ADMIN_ROLE_NAME,
    "CLIENT_ADMIN": CLIENT_ADMIN_ROLE_NAME,
    "MANAGER": MANAGER_ROLE_NAME,
    "EMPLOYEE": EMPLOYEE_ROLE_NAME,
}

DEFAULT_ROLE_SPECS: List[Dict[str, object]] = [
    {
        "name": SUPER_ADMIN_ROLE_NAME,
        "description": (
            "Medhavat Technologies platform creator & vendor authority: "
            "manages subscription licensing, diagnostics, feature flags, and DB health."
        ),
        "permissions": ["*", *ALL_ASSIGNABLE_PERMISSIONS],
        "is_system_role": True,
    },
    {
        "name": CLIENT_ADMIN_ROLE_NAME,
        "description": (
            "Client Organization Administrator: manages custom roles, users, "
            "configurable thresholds, projects, holidays, and external API integrations."
        ),
        "permissions": list(ALL_ASSIGNABLE_PERMISSIONS),
        "is_system_role": True,
    },
    {
        "name": MANAGER_ROLE_NAME,
        "description": (
            "Team Manager / Approver: reviews, approves, or requests mandatory adjustments "
            "on direct-report timesheets and leave requests."
        ),
        "permissions": [
            "dashboard:read",
            "projects:read",
            "users:read",
            "holidays:read",
            "timesheet:read",
            "timesheet:create",
            "timesheet:approve",
            "leave:read",
            "leave:create",
            "leave:approve",
        ],
        "is_system_role": True,
    },
    {
        "name": EMPLOYEE_ROLE_NAME,
        "description": (
            "Employee / Standard User: logs daily/weekly/fortnightly hours against "
            "assigned projects and submits leave requests."
        ),
        "permissions": [
            "dashboard:read",
            "projects:read",
            "holidays:read",
            "timesheet:read",
            "timesheet:create",
            "leave:read",
            "leave:create",
        ],
        "is_system_role": True,
    },
]


async def seed_default_roles(db: AsyncSession) -> Dict[str, Role]:
    """Idempotently seed the 4 default roles (Super Admin, Client Admin, Manager, Employee)."""
    existing_res = await db.execute(select(Role))
    existing_roles = existing_res.scalars().all()

    by_name: Dict[str, Role] = {}
    for role in existing_roles:
        canonical = LEGACY_ROLE_NAME_ALIASES.get(role.name.upper(), role.name)
        if canonical != role.name and canonical not in {r.name for r in existing_roles}:
            role.name = canonical
        by_name[role.name] = role

    for spec in DEFAULT_ROLE_SPECS:
        name = str(spec["name"])
        if name not in by_name:
            role_obj = Role(
                name=name,
                description=str(spec["description"]),
                permissions=list(spec["permissions"]),  # type: ignore[arg-type]
                is_system_role=bool(spec["is_system_role"]),
            )
            db.add(role_obj)
            by_name[name] = role_obj

    await db.flush()
    return by_name


async def list_roles(db: AsyncSession, *, current_user: User) -> List[RoleResponse]:
    """Return roles visible to current_user (hiding Super Admin from non-Super-Admin users)."""
    stmt = select(Role).order_by(Role.is_system_role.desc(), Role.name.asc())
    if not current_user.is_super_admin:
        stmt = stmt.where(func.lower(Role.name) != SUPER_ADMIN_ROLE_NAME.lower())

    result = await db.execute(stmt)
    return [RoleResponse.model_validate(r) for r in result.scalars().all()]


async def create_dynamic_role(
    db: AsyncSession,
    payload: RoleCreateRequest,
    *,
    actor: User,
    client_ip: str | None = None,
) -> RoleResponse:
    """Create a custom RBAC role with dynamic JSON permission array."""
    if payload.name.lower() in {
        SUPER_ADMIN_ROLE_NAME.lower(),
        "super_admin",
        "superadmin",
    }:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ROLE_RESERVED_NAME",
                "detail": "The Super Admin role is reserved for Medhavat Technologies.",
            },
        )

    dup = (
        await db.execute(
            select(Role).where(func.lower(Role.name) == payload.name.lower())
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ROLE_ALREADY_EXISTS",
                "detail": f"A role named '{payload.name}' already exists.",
            },
        )

    new_role = Role(
        name=payload.name,
        description=payload.description,
        permissions=list(payload.permissions),
        is_system_role=False,
    )
    db.add(new_role)
    await db.flush()

    record_audit_log(
        db,
        actor_id=actor.id,
        action="ROLE_CREATED",
        entity_type="roles",
        entity_id=new_role.id,
        ip_address=client_ip,
        payload_diff={
            "name": new_role.name,
            "description": new_role.description,
            "permissions": new_role.permissions,
        },
    )
    await db.commit()
    await db.refresh(new_role)
    return RoleResponse.model_validate(new_role)


async def update_dynamic_role(
    db: AsyncSession,
    role_id: uuid.UUID,
    payload: RoleUpdateRequest,
    *,
    actor: User,
    client_ip: str | None = None,
) -> RoleResponse:
    """Update role description, permissions, or custom role name."""
    role = (
        await db.execute(select(Role).where(Role.id == role_id))
    ).scalar_one_or_none()
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROLE_NOT_FOUND", "detail": "Role not found."},
        )

    if role.name.lower() == SUPER_ADMIN_ROLE_NAME.lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ROLE_SUPER_ADMIN_IMMUTABLE",
                "detail": "The Super Admin role cannot be modified.",
            },
        )

    diff: Dict[str, object] = {}

    if payload.name is not None and payload.name != role.name:
        if role.is_system_role:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "SYSTEM_ROLE_RENAME_FORBIDDEN",
                    "detail": f"System role '{role.name}' cannot be renamed.",
                },
            )
        if payload.name.lower() in {
            SUPER_ADMIN_ROLE_NAME.lower(),
            "super_admin",
            "superadmin",
        }:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "ROLE_RESERVED_NAME",
                    "detail": "The Super Admin role name is reserved.",
                },
            )
        dup = (
            await db.execute(
                select(Role).where(
                    func.lower(Role.name) == payload.name.lower(),
                    Role.id != role.id,
                )
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "ROLE_ALREADY_EXISTS",
                    "detail": f"A role named '{payload.name}' already exists.",
                },
            )
        diff["name"] = {"old": role.name, "new": payload.name}
        role.name = payload.name

    if "description" in payload.model_fields_set and payload.description != role.description:
        diff["description"] = {"old": role.description, "new": payload.description}
        role.description = payload.description

    if payload.permissions is not None:
        # Prevent Client Admin role from locking out its own core admin management permissions
        if role.name.lower() == CLIENT_ADMIN_ROLE_NAME.lower():
            mandatory_admin_perms = {"roles:manage", "users:manage", "settings:manage", "license:manage"}
            missing = mandatory_admin_perms.difference(payload.permissions)
            if missing:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "code": "CLIENT_ADMIN_CORE_PERMISSIONS_REQUIRED",
                        "detail": (
                            f"Client Admin role must retain core permissions: "
                            f"{', '.join(sorted(missing))}."
                        ),
                    },
                )
        if list(payload.permissions) != list(role.permissions):
            diff["permissions"] = {
                "old": list(role.permissions),
                "new": list(payload.permissions),
            }
            role.permissions = list(payload.permissions)

    if diff:
        record_audit_log(
            db,
            actor_id=actor.id,
            action="ROLE_UPDATED",
            entity_type="roles",
            entity_id=role.id,
            ip_address=client_ip,
            payload_diff=diff,
        )
        await db.commit()
        await db.refresh(role)

    return RoleResponse.model_validate(role)
