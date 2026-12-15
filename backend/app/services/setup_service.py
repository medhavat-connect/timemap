"""Business service for first-run setup status inspection and atomic initialization."""

from __future__ import annotations

from typing import Dict, List

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.license import (
    LicenseError,
    compute_license_status,
    normalize_host,
    verify_license_key,
)
from app.core.security import hash_password
from app.db.base import utcnow_naive
from app.models.integration import AuditLog
from app.models.leave import LeaveBalance
from app.models.system import SystemLicense, SystemSettings
from app.models.user import User
from app.schemas.setup import (
    SetupInitializeRequest,
    SetupInitializeResponse,
    SetupLicenseSummary,
    SetupStatusResponse,
)
from app.services.rbac_service import (
    CLIENT_ADMIN_ROLE_NAME,
    DEFAULT_ROLE_SPECS,
    SUPER_ADMIN_ROLE_NAME,
    seed_default_roles,
)


async def get_setup_status(db: AsyncSession) -> SetupStatusResponse:
    """Return current initialization status and non-sensitive license/company summary."""
    settings = get_settings()

    license_res = await db.execute(
        select(SystemLicense).order_by(SystemLicense.activated_at.desc()).limit(1)
    )
    db_license = license_res.scalar_one_or_none()

    settings_res = await db.execute(
        select(SystemSettings).where(SystemSettings.id == 1)
    )
    sys_settings = settings_res.scalar_one_or_none()

    super_admin_count_res = await db.execute(
        select(func.count(User.id)).where(User.is_super_admin.is_(True))
    )
    super_admin_count = int(super_admin_count_res.scalar_one() or 0)

    is_initialized = (
        db_license is not None and sys_settings is not None and super_admin_count > 0
    )
    if not is_initialized:
        return SetupStatusResponse(
            is_initialized=False,
            app_name=settings.APP_NAME,
            configured_host=settings.configured_host,
        )

    active_users_res = await db.execute(
        select(func.count(User.id)).where(User.is_active.is_(True))
    )
    active_users = int(active_users_res.scalar_one() or 0)

    effective_status = compute_license_status(
        db_license.expires_at,
        grace_days=settings.LICENSE_GRACE_DAYS,
    )

    return SetupStatusResponse(
        is_initialized=True,
        app_name=settings.APP_NAME,
        configured_host=settings.configured_host,
        company_name=sys_settings.company_name,
        cycle_type=sys_settings.cycle_type,
        license=SetupLicenseSummary(
            client_name=db_license.client_name,
            max_users=db_license.max_users,
            active_users=active_users,
            bound_host=db_license.bound_host,
            expires_at=db_license.expires_at,
            status=effective_status,
        ),
    )


async def initialize_system(
    db: AsyncSession,
    payload: SetupInitializeRequest,
    *,
    request_host: str | None = None,
    client_ip: str | None = None,
) -> SetupInitializeResponse:
    """Atomically verify Medhavat subscription key, seed RBAC roles, and create Super Admin."""
    settings = get_settings()

    # 1. Prevent re-initialization if license, singleton settings, or any user already exists
    existing_license = (
        await db.execute(select(SystemLicense.id).limit(1))
    ).scalar_one_or_none()
    existing_user = (await db.execute(select(User.id).limit(1))).scalar_one_or_none()
    existing_settings = (
        await db.execute(select(SystemSettings.id).where(SystemSettings.id == 1))
    ).scalar_one_or_none()

    if (
        existing_license is not None
        or existing_user is not None
        or existing_settings is not None
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ALREADY_INITIALIZED",
                "detail": "Timemap has already been initialized.",
            },
        )

    # 2. Cryptographically verify Ed25519 license signature, host binding, and active expiry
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
        http_status = (
            status.HTTP_403_FORBIDDEN
            if exc.code
            in {
                "LICENSE_SIGNATURE_INVALID",
                "LICENSE_HOST_MISMATCH",
                "SUBSCRIPTION_RENEWAL_REQUIRED",
            }
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(
            status_code=http_status,
            detail={"code": exc.code, "detail": exc.message},
        ) from exc

    now_utc = utcnow_naive()
    resolved_company_name = (
        payload.settings.company_name.strip()
        if payload.settings.company_name
        else verified.claims.client_name
    )

    # 3. Persist SystemLicense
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

    # 4. Persist singleton SystemSettings (id=1)
    db_settings = SystemSettings(
        id=1,
        company_name=resolved_company_name,
        cycle_type=payload.settings.cycle_type,
        daily_max_hours=payload.settings.daily_max_hours,
        weekly_target_hours=payload.settings.weekly_target_hours,
        overtime_allowed=payload.settings.overtime_allowed,
        max_daily_hard_cap=payload.settings.max_daily_hard_cap,
        submission_deadline_day=payload.settings.submission_deadline_day,
    )
    db.add(db_settings)

    # 5. Seed default RBAC Roles (Super Admin, Client Admin, Manager, Employee)
    if payload.client_admin is not None:
        if verified.claims.max_users < 2:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "LICENSE_SEAT_LIMIT_REACHED",
                    "detail": "License max_users must be at least 2 to create both Super Admin and Client Admin.",
                },
            )
        if (
            payload.client_admin.email.lower() == payload.super_admin.email.lower()
            or payload.client_admin.employee_code == payload.super_admin.employee_code
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "DUPLICATE_SETUP_ADMIN",
                    "detail": "Super Admin and Client Admin must have distinct email and employee_code.",
                },
            )

    role_by_name = await seed_default_roles(db)
    seeded_role_names = [str(spec["name"]) for spec in DEFAULT_ROLE_SPECS]

    super_admin_role = role_by_name[SUPER_ADMIN_ROLE_NAME]

    # 6. Create initial Super Admin user + optional Client Admin user + current-year LeaveBalance
    super_admin_user = User(
        employee_code=payload.super_admin.employee_code,
        full_name=payload.super_admin.full_name,
        email=str(payload.super_admin.email).lower(),
        password_hash=hash_password(payload.super_admin.password),
        role_id=super_admin_role.id,
        manager_id=None,
        is_super_admin=True,
        is_active=True,
        created_at=now_utc,
        updated_at=now_utc,
    )
    db.add(super_admin_user)
    await db.flush()

    db.add(
        LeaveBalance(
            user_id=super_admin_user.id,
            year=now_utc.year,
        )
    )

    client_admin_user: User | None = None
    if payload.client_admin is not None:
        client_admin_role = role_by_name[CLIENT_ADMIN_ROLE_NAME]
        client_admin_user = User(
            employee_code=payload.client_admin.employee_code,
            full_name=payload.client_admin.full_name,
            email=str(payload.client_admin.email).lower(),
            password_hash=hash_password(payload.client_admin.password),
            role_id=client_admin_role.id,
            manager_id=None,
            is_super_admin=False,
            is_active=True,
            created_at=now_utc,
            updated_at=now_utc,
        )
        db.add(client_admin_user)
        await db.flush()
        db.add(
            LeaveBalance(
                user_id=client_admin_user.id,
                year=now_utc.year,
            )
        )

    active_users_created = 2 if client_admin_user is not None else 1

    # 7. Write immutable AuditLog record
    db.add(
        AuditLog(
            actor_id=super_admin_user.id,
            action="SYSTEM_INITIALIZED",
            entity_type="system_license",
            entity_id=db_license.id,
            ip_address=client_ip,
            payload_diff={
                "client_id": verified.claims.client_id,
                "client_name": verified.claims.client_name,
                "license_code": verified.claims.license_code,
                "max_users": verified.claims.max_users,
                "bound_host": verified.claims.allowed_domain_or_localhost,
                "company_name": resolved_company_name,
                "cycle_type": payload.settings.cycle_type,
                "super_admin_email": super_admin_user.email,
                "client_admin_email": client_admin_user.email if client_admin_user else None,
            },
            created_at=now_utc,
        )
    )

    await db.commit()

    return SetupInitializeResponse(
        initialized=True,
        company_name=resolved_company_name,
        cycle_type=db_settings.cycle_type,
        super_admin_id=super_admin_user.id,
        super_admin_email=super_admin_user.email,
        client_admin_id=client_admin_user.id if client_admin_user else None,
        client_admin_email=client_admin_user.email if client_admin_user else None,
        seeded_roles=seeded_role_names,
        license=SetupLicenseSummary(
            client_name=db_license.client_name,
            max_users=db_license.max_users,
            active_users=active_users_created,
            bound_host=db_license.bound_host,
            expires_at=db_license.expires_at,
            status=db_license.status,
        ),
    )
