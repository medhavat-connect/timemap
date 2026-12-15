"""User CRUD business service enforcing license max_users seat cap and Super Admin directory hiding."""

from __future__ import annotations

from typing import Dict, List, Tuple
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.middleware import require_available_seat
from app.core.security import hash_password, refresh_token_store
from app.db.base import utcnow_naive
from app.models.leave import LeaveBalance
from app.models.user import Role, User
from app.schemas.user import UserCreateRequest, UserResponse, UserUpdateRequest
from app.services.audit_service import record_audit_log
from app.services.rbac_service import SUPER_ADMIN_ROLE_NAME
from app.services.webhook_service import webhook_dispatcher


def _serialize_user(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        employee_code=user.employee_code,
        full_name=user.full_name,
        email=user.email,
        role_id=user.role_id,
        role_name=user.role.name if user.role else "",
        manager_id=user.manager_id,
        is_super_admin=user.is_super_admin,
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


async def _validate_role_assignment(
    db: AsyncSession, role_id: uuid.UUID, *, actor: User
) -> Role:
    role = (
        await db.execute(select(Role).where(Role.id == role_id))
    ).scalar_one_or_none()
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROLE_NOT_FOUND", "detail": "Specified role does not exist."},
        )
    if (
        role.name.lower() == SUPER_ADMIN_ROLE_NAME.lower()
        and not actor.is_super_admin
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ROLE_SUPER_ADMIN_RESTRICTED",
                "detail": "Only Medhavat Technologies Super Admin may assign the Super Admin role.",
            },
        )
    return role


async def _validate_manager_assignment(
    db: AsyncSession,
    manager_id: uuid.UUID | None,
    *,
    actor: User,
    target_user_id: uuid.UUID | None = None,
) -> None:
    if manager_id is None:
        return
    if target_user_id is not None and manager_id == target_user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_MANAGER_SELF_REFERENCE",
                "detail": "A user cannot be assigned as their own manager.",
            },
        )
    manager = (
        await db.execute(select(User).where(User.id == manager_id))
    ).scalar_one_or_none()
    if manager is None or (manager.is_super_admin and not actor.is_super_admin):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "MANAGER_NOT_FOUND",
                "detail": "Specified manager user does not exist.",
            },
        )


async def list_users(
    db: AsyncSession,
    *,
    current_user: User,
    page: int = 1,
    per_page: int = 20,
    is_active: bool | None = None,
    role_id: uuid.UUID | None = None,
    search: str | None = None,
) -> Tuple[List[UserResponse], int]:
    """List users with pagination; hides Super Admin accounts from regular client users (PRD §3.1)."""
    filters = []
    if not current_user.is_super_admin:
        filters.append(User.is_super_admin.is_(False))
    if is_active is not None:
        filters.append(User.is_active.is_(is_active))
    if role_id is not None:
        filters.append(User.role_id == role_id)
    if search and search.strip():
        pattern = f"%{search.strip().lower()}%"
        filters.append(
            or_(
                func.lower(User.full_name).like(pattern),
                func.lower(User.email).like(pattern),
                func.lower(User.employee_code).like(pattern),
            )
        )

    count_stmt = select(func.count(User.id))
    if filters:
        count_stmt = count_stmt.where(*filters)
    total = int((await db.execute(count_stmt)).scalar_one() or 0)

    offset = (page - 1) * per_page
    query_stmt = (
        select(User)
        .options(selectinload(User.role))
        .order_by(User.created_at.desc())
        .offset(offset)
        .limit(per_page)
    )
    if filters:
        query_stmt = query_stmt.where(*filters)

    rows = (await db.execute(query_stmt)).scalars().all()
    return [_serialize_user(u) for u in rows], total


async def get_user_by_id(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    current_user: User,
) -> UserResponse:
    """Fetch a single user; enforces Super Admin directory invisibility for non-Super-Admins."""
    user = (
        await db.execute(
            select(User).options(selectinload(User.role)).where(User.id == user_id)
        )
    ).scalar_one_or_none()

    if user is None or (user.is_super_admin and not current_user.is_super_admin):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "detail": "User not found."},
        )
    return _serialize_user(user)


async def create_user_account(
    db: AsyncSession,
    payload: UserCreateRequest,
    *,
    actor: User,
    client_ip: str | None = None,
) -> UserResponse:
    """Create a new user account enforcing license max_users seat cap and Argon2id hashing."""
    if payload.is_active:
        await require_available_seat(db)

    role = await _validate_role_assignment(db, payload.role_id, actor=actor)
    await _validate_manager_assignment(db, payload.manager_id, actor=actor)

    dup_email = (
        await db.execute(select(User.id).where(User.email == payload.email))
    ).scalar_one_or_none()
    if dup_email is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "USER_EMAIL_EXISTS",
                "detail": f"A user with email '{payload.email}' already exists.",
            },
        )

    dup_code = (
        await db.execute(
            select(User.id).where(User.employee_code == payload.employee_code)
        )
    ).scalar_one_or_none()
    if dup_code is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "USER_EMPLOYEE_CODE_EXISTS",
                "detail": f"A user with employee_code '{payload.employee_code}' already exists.",
            },
        )

    now_utc = utcnow_naive()
    is_super = role.name.lower() == SUPER_ADMIN_ROLE_NAME.lower()

    new_user = User(
        employee_code=payload.employee_code,
        full_name=payload.full_name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role_id=role.id,
        manager_id=payload.manager_id,
        is_super_admin=is_super,
        is_active=payload.is_active,
        created_at=now_utc,
        updated_at=now_utc,
    )
    db.add(new_user)
    await db.flush()

    db.add(
        LeaveBalance(
            user_id=new_user.id,
            year=now_utc.year,
            annual_days=payload.annual_leave_days,
            casual_days=payload.casual_leave_days,
            sick_days=payload.sick_leave_days,
        )
    )

    record_audit_log(
        db,
        actor_id=actor.id,
        action="USER_CREATED",
        entity_type="users",
        entity_id=new_user.id,
        ip_address=client_ip,
        payload_diff={
            "employee_code": new_user.employee_code,
            "full_name": new_user.full_name,
            "email": new_user.email,
            "role": role.name,
            "manager_id": str(new_user.manager_id) if new_user.manager_id else None,
            "is_active": new_user.is_active,
        },
    )
    await db.commit()

    await webhook_dispatcher.dispatch_event(
        db,
        event_type="user.created",
        event_data={
            "user_id": str(new_user.id),
            "employee_code": new_user.employee_code,
            "full_name": new_user.full_name,
            "email": new_user.email,
            "role": role.name,
            "is_active": new_user.is_active,
        },
    )

    refreshed = (
        await db.execute(
            select(User).options(selectinload(User.role)).where(User.id == new_user.id)
        )
    ).scalar_one()
    return _serialize_user(refreshed)


async def update_user_account(
    db: AsyncSession,
    user_id: uuid.UUID,
    payload: UserUpdateRequest,
    *,
    actor: User,
    client_ip: str | None = None,
) -> UserResponse:
    """Update user fields, enforcing seat caps on reactivation and revoking sessions on deactivation."""
    user = (
        await db.execute(
            select(User).options(selectinload(User.role)).where(User.id == user_id)
        )
    ).scalar_one_or_none()

    if user is None or (user.is_super_admin and not actor.is_super_admin):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "detail": "User not found."},
        )

    diff: Dict[str, object] = {}
    fields_set = payload.model_fields_set

    if "is_active" in fields_set and payload.is_active is not None:
        if payload.is_active is False and user.id == actor.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "SELF_DEACTIVATION_FORBIDDEN",
                    "detail": "You cannot deactivate your own active account.",
                },
            )
        # Seat enforcement when reactivating a previously deactivated user!
        if payload.is_active is True and not user.is_active:
            await require_available_seat(db)

        if payload.is_active != user.is_active:
            diff["is_active"] = {"old": user.is_active, "new": payload.is_active}
            user.is_active = payload.is_active

    if "email" in fields_set and payload.email is not None and payload.email != user.email:
        dup_email = (
            await db.execute(
                select(User.id).where(User.email == payload.email, User.id != user.id)
            )
        ).scalar_one_or_none()
        if dup_email is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "USER_EMAIL_EXISTS",
                    "detail": f"A user with email '{payload.email}' already exists.",
                },
            )
        diff["email"] = {"old": user.email, "new": payload.email}
        user.email = payload.email

    if (
        "employee_code" in fields_set
        and payload.employee_code is not None
        and payload.employee_code != user.employee_code
    ):
        dup_code = (
            await db.execute(
                select(User.id).where(
                    User.employee_code == payload.employee_code, User.id != user.id
                )
            )
        ).scalar_one_or_none()
        if dup_code is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "USER_EMPLOYEE_CODE_EXISTS",
                    "detail": f"A user with employee_code '{payload.employee_code}' already exists.",
                },
            )
        diff["employee_code"] = {
            "old": user.employee_code,
            "new": payload.employee_code,
        }
        user.employee_code = payload.employee_code

    if (
        "full_name" in fields_set
        and payload.full_name is not None
        and payload.full_name != user.full_name
    ):
        diff["full_name"] = {"old": user.full_name, "new": payload.full_name}
        user.full_name = payload.full_name

    if (
        "role_id" in fields_set
        and payload.role_id is not None
        and payload.role_id != user.role_id
    ):
        new_role = await _validate_role_assignment(db, payload.role_id, actor=actor)
        diff["role_id"] = {"old": str(user.role_id), "new": str(new_role.id)}
        user.role_id = new_role.id
        user.is_super_admin = new_role.name.lower() == SUPER_ADMIN_ROLE_NAME.lower()

    if "manager_id" in fields_set and payload.manager_id != user.manager_id:
        await _validate_manager_assignment(
            db, payload.manager_id, actor=actor, target_user_id=user.id
        )
        diff["manager_id"] = {
            "old": str(user.manager_id) if user.manager_id else None,
            "new": str(payload.manager_id) if payload.manager_id else None,
        }
        user.manager_id = payload.manager_id

    revoke_sessions = False
    if "password" in fields_set and payload.password is not None:
        user.password_hash = hash_password(payload.password)
        diff["password_changed"] = True
        revoke_sessions = True

    if "is_active" in diff and user.is_active is False:
        revoke_sessions = True

    if diff:
        user.updated_at = utcnow_naive()
        action_name = (
            "USER_DEACTIVATED"
            if ("is_active" in diff and user.is_active is False)
            else "USER_UPDATED"
        )
        record_audit_log(
            db,
            actor_id=actor.id,
            action=action_name,
            entity_type="users",
            entity_id=user.id,
            ip_address=client_ip,
            payload_diff=diff,
        )
        await db.commit()
        if revoke_sessions:
            refresh_token_store.revoke_all_for_user(user.id)

    refreshed = (
        await db.execute(
            select(User).options(selectinload(User.role)).where(User.id == user.id)
        )
    ).scalar_one()
    return _serialize_user(refreshed)
