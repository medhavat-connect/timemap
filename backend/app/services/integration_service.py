"""External Application Integrations Service: Scoped API Keys, Payroll Export, HRIS/ERP Sync & License Renewal."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
import secrets
from typing import Dict, List
import uuid

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.api_key_auth import generate_scoped_api_key
from app.core.config import get_settings
from app.core.license import LicenseError, normalize_host, verify_license_key
from app.core.security import hash_password, refresh_token_store
from app.db.base import utcnow_naive
from app.models.integration import ApiKey
from app.models.leave import LeaveBalance
from app.models.project import Project, ProjectAssignment
from app.models.system import SystemLicense
from app.models.timesheet import Timesheet
from app.models.user import Role, User
from app.schemas.integration import (
    ApiKeyCreatedResponse,
    ApiKeyCreateRequest,
    ApiKeyResponse,
    ErpProjectsSyncRequest,
    ErpProjectsSyncResult,
    ExportedTimesheetEntryItem,
    ExportedTimesheetItem,
    HrisUsersSyncRequest,
    HrisUsersSyncResult,
    LicenseActivateRequest,
    LicenseDetailResponse,
)
from app.services.audit_service import NIL_UUID, record_audit_log
from app.services.rbac_service import EMPLOYEE_ROLE_NAME, SUPER_ADMIN_ROLE_NAME


async def list_api_keys(db: AsyncSession) -> List[ApiKeyResponse]:
    """List configured external integration API keys (without raw key or SHA-256 hash)."""
    rows = (
        await db.execute(select(ApiKey).order_by(ApiKey.name.asc()))
    ).scalars().all()
    return [ApiKeyResponse.model_validate(r) for r in rows]


async def create_api_key(
    db: AsyncSession,
    payload: ApiKeyCreateRequest,
    *,
    actor: User,
    client_ip: str | None = None,
) -> ApiKeyCreatedResponse:
    """Create a scoped external API key, store ONLY its SHA-256 hash, and return raw_key once."""
    raw_key, key_prefix, key_hash = generate_scoped_api_key()

    row = ApiKey(
        name=payload.name,
        key_prefix=key_prefix,
        key_hash=key_hash,
        scopes=list(payload.scopes),
        is_active=True,
        last_used_at=None,
    )
    db.add(row)
    await db.flush()

    record_audit_log(
        db,
        actor_id=actor.id,
        action="API_KEY_CREATED",
        entity_type="api_keys",
        entity_id=row.id,
        ip_address=client_ip,
        payload_diff={
            "name": row.name,
            "key_prefix": row.key_prefix,
            "scopes": row.scopes,
        },
    )
    await db.commit()
    await db.refresh(row)

    return ApiKeyCreatedResponse(
        id=row.id,
        name=row.name,
        key_prefix=row.key_prefix,
        scopes=list(row.scopes),
        is_active=row.is_active,
        last_used_at=row.last_used_at,
        raw_key=raw_key,
    )


async def revoke_and_delete_api_key(
    db: AsyncSession,
    key_id: uuid.UUID,
    *,
    actor: User,
    client_ip: str | None = None,
) -> Dict[str, object]:
    """Delete an external API key so future X-API-Key calls fail immediately."""
    row = (
        await db.execute(select(ApiKey).where(ApiKey.id == key_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "API_KEY_NOT_FOUND", "detail": "API key not found."},
        )

    snapshot = {
        "name": row.name,
        "key_prefix": row.key_prefix,
        "scopes": row.scopes,
    }
    await db.delete(row)
    record_audit_log(
        db,
        actor_id=actor.id,
        action="API_KEY_DELETED",
        entity_type="api_keys",
        entity_id=key_id,
        ip_address=client_ip,
        payload_diff=snapshot,
    )
    await db.commit()
    return {"deleted": True, "id": str(key_id)}


async def export_timesheets_for_integration(
    db: AsyncSession,
    *,
    status_filter: str = "APPROVED",
    from_date: date | None = None,
    to_date: date | None = None,
    employee_code: str | None = None,
) -> List[ExportedTimesheetItem]:
    """Export timesheets (default `status=APPROVED`) for external Payroll/ERP consumers (`timesheets:read`)."""
    stmt = (
        select(Timesheet, User)
        .join(User, User.id == Timesheet.user_id)
        .options(selectinload(Timesheet.entries))
        .order_by(Timesheet.week_start_date.desc(), User.employee_code.asc())
    )
    if status_filter and status_filter.upper() != "ALL":
        stmt = stmt.where(Timesheet.status == status_filter.upper())
    if from_date is not None:
        stmt = stmt.where(Timesheet.week_start_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(Timesheet.week_end_date <= to_date)
    if employee_code:
        stmt = stmt.where(User.employee_code == employee_code.strip())

    rows = (await db.execute(stmt)).all()
    if not rows:
        return []

    project_ids = {
        entry.project_id for ts, _ in rows for entry in ts.entries
    }
    projects_by_id: Dict[uuid.UUID, Project] = {}
    if project_ids:
        proj_rows = (
            await db.execute(select(Project).where(Project.id.in_(project_ids)))
        ).scalars().all()
        projects_by_id = {p.id: p for p in proj_rows}

    exported: List[ExportedTimesheetItem] = []
    for ts, owner in rows:
        entry_items: List[ExportedTimesheetEntryItem] = []
        for entry in sorted(ts.entries, key=lambda e: (e.work_date, str(e.project_id))):
            proj = projects_by_id.get(entry.project_id)
            entry_items.append(
                ExportedTimesheetEntryItem(
                    project_code=proj.code if proj else "UNKNOWN",
                    project_name=proj.name if proj else "Unknown Project",
                    is_billable=proj.is_billable if proj else False,
                    work_date=entry.work_date,
                    hours=Decimal(str(entry.hours)).quantize(Decimal("0.01")),
                    task_note=entry.task_note,
                )
            )
        exported.append(
            ExportedTimesheetItem(
                id=ts.id,
                employee_code=owner.employee_code,
                employee_name=owner.full_name,
                employee_email=owner.email,
                period_code=ts.period_code,
                week_start_date=ts.week_start_date,
                week_end_date=ts.week_end_date,
                total_hours=Decimal(str(ts.total_hours)).quantize(Decimal("0.01")),
                status=ts.status,
                submitted_at=ts.submitted_at,
                approved_at=ts.approved_at,
                entries=entry_items,
            )
        )
    return exported


async def sync_users_from_hris(
    db: AsyncSession,
    payload: HrisUsersSyncRequest,
    *,
    api_key: ApiKey,
    client_ip: str | None = None,
) -> HrisUsersSyncResult:
    """Provision, update, and deactivate employees from external HRIS (`users:sync`), enforcing license `max_users`."""
    settings = get_settings()
    db_license = (
        await db.execute(
            select(SystemLicense).order_by(SystemLicense.activated_at.desc()).limit(1)
        )
    ).scalar_one_or_none()
    if db_license is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "SETUP_REQUIRED", "detail": "System is not initialized."},
        )

    verified = verify_license_key(
        db_license.license_key,
        settings.normalized_public_key_pem,
        grace_days=settings.LICENSE_GRACE_DAYS,
    )
    max_users = verified.claims.max_users

    # Load roles map (forbid HRIS sync from assigning Super Admin role)
    all_roles = (await db.execute(select(Role))).scalars().all()
    roles_by_lower = {r.name.lower(): r for r in all_roles}
    default_emp_role = roles_by_lower.get(EMPLOYEE_ROLE_NAME.lower())
    if default_emp_role is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "DEFAULT_ROLE_MISSING", "detail": "Employee role missing."},
        )

    existing_users = (await db.execute(select(User))).scalars().all()
    by_code: Dict[str, User] = {u.employee_code: u for u in existing_users}
    by_email: Dict[str, User] = {u.email.lower(): u for u in existing_users}

    current_active = sum(1 for u in existing_users if u.is_active)

    # Calculate net seat delta before mutating so the batch fails atomically if max_users would be exceeded
    projected_delta = 0
    seen_codes: set[str] = set()
    for item in payload.users:
        if item.employee_code in seen_codes:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "HRIS_SYNC_DUPLICATE_EMPLOYEE_CODE",
                    "detail": f"Duplicate employee_code '{item.employee_code}' in sync payload.",
                },
            )
        seen_codes.add(item.employee_code)

        if item.role_name.strip().lower() == SUPER_ADMIN_ROLE_NAME.lower():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "ROLE_SUPER_ADMIN_RESTRICTED",
                    "detail": "HRIS sync cannot assign the Super Admin role.",
                },
            )

        existing = by_code.get(item.employee_code) or by_email.get(item.email.lower())
        if existing is not None and existing.is_super_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "SUPER_ADMIN_SYNC_FORBIDDEN",
                    "detail": "HRIS sync cannot modify Super Admin accounts.",
                },
            )

        if existing is None:
            if item.is_active:
                projected_delta += 1
        else:
            if not existing.is_active and item.is_active:
                projected_delta += 1
            elif existing.is_active and not item.is_active:
                projected_delta -= 1

    if current_active + projected_delta > max_users:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "LICENSE_SEAT_LIMIT_REACHED",
                "detail": (
                    f"HRIS sync requires {current_active + projected_delta} active seats, "
                    f"exceeding licensed max_users ({max_users})."
                ),
            },
        )

    now_utc = utcnow_naive()
    created_count = 0
    updated_count = 0
    deactivated_count = 0
    deactivated_user_ids: List[uuid.UUID] = []

    # Pass 1: Upsert user records
    for item in payload.users:
        target_role = roles_by_lower.get(
            item.role_name.strip().lower(), default_emp_role
        )
        existing = by_code.get(item.employee_code) or by_email.get(item.email.lower())

        if existing is None:
            generated_pw = f"MlkSync#{secrets.token_urlsafe(16)}1aA!"
            new_user = User(
                employee_code=item.employee_code,
                full_name=item.full_name,
                email=item.email.lower(),
                password_hash=hash_password(generated_pw),
                role_id=target_role.id,
                manager_id=None,
                is_super_admin=False,
                is_active=item.is_active,
                created_at=now_utc,
                updated_at=now_utc,
            )
            db.add(new_user)
            await db.flush()
            db.add(LeaveBalance(user_id=new_user.id, year=now_utc.year))
            by_code[new_user.employee_code] = new_user
            by_email[new_user.email] = new_user
            created_count += 1
        else:
            was_active = existing.is_active
            existing.employee_code = item.employee_code
            existing.full_name = item.full_name
            existing.email = item.email.lower()
            existing.role_id = target_role.id
            existing.is_active = item.is_active
            existing.updated_at = now_utc
            by_code[existing.employee_code] = existing
            by_email[existing.email] = existing
            updated_count += 1
            if was_active and not item.is_active:
                deactivated_count += 1
                deactivated_user_ids.append(existing.id)

    # Pass 2: Link manager_employee_code relationships across batch & existing directory
    for item in payload.users:
        if item.manager_employee_code is not None:
            user_obj = by_code[item.employee_code]
            mgr_obj = by_code.get(item.manager_employee_code.strip())
            if mgr_obj and mgr_obj.id != user_obj.id and not mgr_obj.is_super_admin:
                user_obj.manager_id = mgr_obj.id

    final_active = int(
        (
            await db.execute(
                select(func.count(User.id)).where(User.is_active.is_(True))
            )
        ).scalar_one()
        or 0
    )

    record_audit_log(
        db,
        actor_id=None,
        action="HRIS_USERS_SYNCED",
        entity_type="api_keys",
        entity_id=api_key.id,
        ip_address=client_ip,
        payload_diff={
            "api_key_name": api_key.name,
            "created": created_count,
            "updated": updated_count,
            "deactivated": deactivated_count,
            "active_users": final_active,
        },
    )
    await db.commit()

    for uid in deactivated_user_ids:
        refresh_token_store.revoke_all_for_user(uid)

    return HrisUsersSyncResult(
        created=created_count,
        updated=updated_count,
        deactivated=deactivated_count,
        active_users=final_active,
        max_users=max_users,
    )


async def sync_projects_from_erp(
    db: AsyncSession,
    payload: ErpProjectsSyncRequest,
    *,
    api_key: ApiKey,
    client_ip: str | None = None,
) -> ErpProjectsSyncResult:
    """Upsert project codes and optional user assignments from external ERP (`projects:sync`)."""
    existing_projects = (await db.execute(select(Project))).scalars().all()
    by_code: Dict[str, Project] = {p.code.upper(): p for p in existing_projects}

    users_by_code: Dict[str, User] = {
        u.employee_code: u
        for u in (
            await db.execute(select(User).where(User.is_super_admin.is_(False)))
        )
        .scalars()
        .all()
    }

    created_count = 0
    updated_count = 0

    for item in payload.projects:
        code = item.code.upper()
        proj = by_code.get(code)
        if proj is None:
            proj = Project(
                code=code,
                name=item.name,
                client_name=item.client_name,
                is_billable=item.is_billable,
                status=item.status,
            )
            db.add(proj)
            await db.flush()
            by_code[code] = proj
            created_count += 1
        else:
            proj.name = item.name
            proj.client_name = item.client_name
            proj.is_billable = item.is_billable
            proj.status = item.status
            updated_count += 1

        if item.assigned_employee_codes is not None:
            await db.execute(
                delete(ProjectAssignment).where(
                    ProjectAssignment.project_id == proj.id
                )
            )
            target_uids = {
                users_by_code[emp_code.strip()].id
                for emp_code in item.assigned_employee_codes
                if emp_code.strip() in users_by_code
            }
            for uid in target_uids:
                db.add(ProjectAssignment(user_id=uid, project_id=proj.id))

    record_audit_log(
        db,
        actor_id=None,
        action="ERP_PROJECTS_SYNCED",
        entity_type="api_keys",
        entity_id=api_key.id,
        ip_address=client_ip,
        payload_diff={
            "api_key_name": api_key.name,
            "created": created_count,
            "updated": updated_count,
            "total_synced": len(payload.projects),
        },
    )
    await db.commit()

    return ErpProjectsSyncResult(
        created=created_count,
        updated=updated_count,
        total_synced=len(payload.projects),
    )


async def get_active_license_detail(db: AsyncSession) -> LicenseDetailResponse:
    """Return decoded & verified active Medhavat subscription license metadata (`GET /api/v1/license`)."""
    settings = get_settings()
    db_license = (
        await db.execute(
            select(SystemLicense).order_by(SystemLicense.activated_at.desc()).limit(1)
        )
    ).scalar_one_or_none()
    if db_license is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "LICENSE_NOT_FOUND", "detail": "No license activated."},
        )

    verified = verify_license_key(
        db_license.license_key,
        settings.normalized_public_key_pem,
        grace_days=settings.LICENSE_GRACE_DAYS,
    )
    active_users = int(
        (
            await db.execute(
                select(func.count(User.id)).where(User.is_active.is_(True))
            )
        ).scalar_one()
        or 0
    )
    return LicenseDetailResponse(
        client_id=verified.claims.client_id,
        license_code=verified.claims.license_code,
        client_name=verified.claims.client_name,
        max_users=verified.claims.max_users,
        active_users=active_users,
        bound_host=db_license.bound_host,
        issued_at=verified.claims.issued_at,
        expires_at=verified.claims.expires_at,
        features=verified.claims.features,
        status=verified.status,
        activated_at=db_license.activated_at,
    )


async def activate_renewed_license(
    db: AsyncSession,
    payload: LicenseActivateRequest,
    *,
    actor: User,
    request_host: str | None = None,
    client_ip: str | None = None,
) -> LicenseDetailResponse:
    """Validate and activate a renewed/upgraded Medhavat subscription key (`POST /api/v1/license/activate`)."""
    settings = get_settings()
    hosts_to_check = [
        h for h in {normalize_host(request_host), settings.configured_host} if h
    ]
    try:
        verified = verify_license_key(
            payload.license_key,
            settings.normalized_public_key_pem,
            expected_hosts=hosts_to_check,
            grace_days=settings.LICENSE_GRACE_DAYS,
            reject_if_past_expiry=True,
        )
    except LicenseError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": exc.code, "detail": exc.message},
        ) from exc

    active_users = int(
        (
            await db.execute(
                select(func.count(User.id)).where(User.is_active.is_(True))
            )
        ).scalar_one()
        or 0
    )
    if active_users > verified.claims.max_users:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "LICENSE_SEATS_BELOW_ACTIVE_USERS",
                "detail": (
                    f"New license allows {verified.claims.max_users} seats, "
                    f"but {active_users} users are currently active."
                ),
            },
        )

    now_utc = utcnow_naive()
    db_license = (
        await db.execute(
            select(SystemLicense).order_by(SystemLicense.activated_at.desc()).limit(1)
        )
    ).scalar_one_or_none()

    if db_license is None:
        db_license = SystemLicense(
            license_key=verified.raw_key,
            client_name=verified.claims.client_name,
            max_users=verified.claims.max_users,
            bound_host=verified.claims.allowed_domain_or_localhost,
            expires_at=verified.claims.expires_at_naive_utc,
            status=verified.status,
            activated_at=now_utc,
        )
        db.add(db_license)
        await db.flush()
    else:
        db_license.license_key = verified.raw_key
        db_license.client_name = verified.claims.client_name
        db_license.max_users = verified.claims.max_users
        db_license.bound_host = verified.claims.allowed_domain_or_localhost
        db_license.expires_at = verified.claims.expires_at_naive_utc
        db_license.status = verified.status
        db_license.activated_at = now_utc

    record_audit_log(
        db,
        actor_id=actor.id,
        action="LICENSE_ACTIVATED",
        entity_type="system_license",
        entity_id=db_license.id if db_license else NIL_UUID,
        ip_address=client_ip,
        payload_diff={
            "license_code": verified.claims.license_code,
            "client_name": verified.claims.client_name,
            "max_users": verified.claims.max_users,
            "expires_at": verified.claims.expires_at.isoformat(),
        },
    )
    await db.commit()
    return await get_active_license_detail(db)
