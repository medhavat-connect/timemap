"""Authentication service: login, brute-force lockout, refresh rotation, logout, and audit logging."""

from __future__ import annotations

from typing import Tuple

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.rate_limit import login_rate_limiter
from app.core.security import (
    ACCESS_TOKEN_TTL_SECONDS,
    RefreshTokenValidationError,
    create_access_token,
    hash_password,
    password_needs_rehash,
    refresh_token_store,
    verify_password,
)
from app.models.user import User
from app.schemas.auth import AuthenticatedUserProfile, AuthTokenData, LoginRequest
from app.services.audit_service import NIL_UUID, record_audit_log


# Precomputed dummy Argon2id hash to equalize timing when email does not exist
_DUMMY_ARGON2_HASH = hash_password("DummyTimingEqualizer#2026!")


def build_user_profile(user: User) -> AuthenticatedUserProfile:
    role_name = user.role.name if user.role else ""
    perms = list(user.role.permissions) if user.role and user.role.permissions else []
    if user.is_super_admin and "*" not in perms:
        perms = ["*", *perms]

    return AuthenticatedUserProfile(
        id=user.id,
        employee_code=user.employee_code,
        full_name=user.full_name,
        email=user.email,
        role_id=user.role_id,
        role_name=role_name,
        manager_id=user.manager_id,
        is_super_admin=user.is_super_admin,
        is_active=user.is_active,
        permissions=perms,
    )


async def authenticate_user(
    db: AsyncSession,
    payload: LoginRequest,
    *,
    client_ip: str | None = None,
) -> Tuple[AuthTokenData, str]:
    """Verify credentials with rate-limit lockout and return (AuthTokenData, raw_refresh_token)."""
    remaining_lock = login_rate_limiter.get_remaining_lockout_seconds(
        client_ip, payload.email
    )
    if remaining_lock > 0:
        record_audit_log(
            db,
            action="AUTH_LOGIN_LOCKED",
            entity_type="auth",
            entity_id=NIL_UUID,
            actor_id=None,
            ip_address=client_ip,
            payload_diff={
                "email": payload.email,
                "retry_after_seconds": remaining_lock,
            },
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "AUTH_ACCOUNT_TEMP_LOCKED",
                "detail": "Too many failed login attempts. Account is locked for 15 minutes.",
                "retry_after_seconds": remaining_lock,
            },
            headers={"Retry-After": str(remaining_lock)},
        )

    result = await db.execute(
        select(User)
        .options(selectinload(User.role))
        .where(User.email == payload.email)
    )
    user = result.scalar_one_or_none()

    if user is None:
        verify_password(payload.password, _DUMMY_ARGON2_HASH)
        just_locked, lock_secs = login_rate_limiter.record_failure(
            client_ip, payload.email
        )
        record_audit_log(
            db,
            action="AUTH_LOGIN_LOCKED" if just_locked else "AUTH_LOGIN_FAILED",
            entity_type="auth",
            entity_id=NIL_UUID,
            actor_id=None,
            ip_address=client_ip,
            payload_diff={
                "email": payload.email,
                "reason": "invalid_credentials",
                "locked": just_locked,
                **(
                    {"retry_after_seconds": lock_secs}
                    if just_locked
                    else {}
                ),
            },
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "AUTH_INVALID_CREDENTIALS",
                "detail": "Invalid email or password.",
            },
        )

    password_ok = verify_password(payload.password, user.password_hash)
    if not password_ok or not user.is_active:
        just_locked, lock_secs = login_rate_limiter.record_failure(
            client_ip, payload.email
        )
        record_audit_log(
            db,
            action="AUTH_LOGIN_LOCKED" if just_locked else "AUTH_LOGIN_FAILED",
            entity_type="users",
            entity_id=user.id,
            actor_id=user.id,
            ip_address=client_ip,
            payload_diff={
                "email": payload.email,
                "reason": "inactive_user" if password_ok else "invalid_credentials",
                "locked": just_locked,
                **(
                    {"retry_after_seconds": lock_secs}
                    if just_locked
                    else {}
                ),
            },
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "AUTH_USER_INACTIVE"
                if (password_ok and not user.is_active)
                else "AUTH_INVALID_CREDENTIALS",
                "detail": "User account is deactivated."
                if (password_ok and not user.is_active)
                else "Invalid email or password.",
            },
        )

    login_rate_limiter.record_success(client_ip, payload.email)

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    profile = build_user_profile(user)
    access_token = create_access_token(
        user_id=user.id,
        email=user.email,
        role_name=profile.role_name,
        role_id=user.role_id,
        is_super_admin=user.is_super_admin,
        permissions=profile.permissions,
    )
    raw_refresh_token = refresh_token_store.issue(user.id)

    record_audit_log(
        db,
        action="AUTH_LOGIN_SUCCESS",
        entity_type="users",
        entity_id=user.id,
        actor_id=user.id,
        ip_address=client_ip,
        payload_diff={"email": user.email, "role": profile.role_name},
    )
    await db.commit()

    return (
        AuthTokenData(
            access_token=access_token,
            expires_in=ACCESS_TOKEN_TTL_SECONDS,
            user=profile,
            permissions=profile.permissions,
        ),
        raw_refresh_token,
    )


async def rotate_session_tokens(
    db: AsyncSession,
    raw_refresh_token: str | None,
    *,
    client_ip: str | None = None,
) -> Tuple[AuthTokenData, str]:
    """Rotate opaque refresh cookie, revoke old token, and issue a fresh 15-min access JWT."""
    try:
        user_id, new_raw_refresh = refresh_token_store.rotate(raw_refresh_token or "")
    except RefreshTokenValidationError as exc:
        record_audit_log(
            db,
            action="AUTH_REFRESH_REJECTED",
            entity_type="auth",
            entity_id=NIL_UUID,
            actor_id=None,
            ip_address=client_ip,
            payload_diff={"code": exc.code, "reason": exc.message},
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": exc.code, "detail": exc.message},
        ) from exc

    result = await db.execute(
        select(User).options(selectinload(User.role)).where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        refresh_token_store.revoke_all_for_user(user_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "AUTH_USER_INACTIVE",
                "detail": "User account is inactive or no longer exists.",
            },
        )

    profile = build_user_profile(user)
    access_token = create_access_token(
        user_id=user.id,
        email=user.email,
        role_name=profile.role_name,
        role_id=user.role_id,
        is_super_admin=user.is_super_admin,
        permissions=profile.permissions,
    )

    record_audit_log(
        db,
        action="AUTH_TOKEN_REFRESHED",
        entity_type="users",
        entity_id=user.id,
        actor_id=user.id,
        ip_address=client_ip,
        payload_diff={"email": user.email},
    )
    await db.commit()

    return (
        AuthTokenData(
            access_token=access_token,
            expires_in=ACCESS_TOKEN_TTL_SECONDS,
            user=profile,
            permissions=profile.permissions,
        ),
        new_raw_refresh,
    )


async def logout_session(
    db: AsyncSession,
    raw_refresh_token: str | None,
    *,
    actor_id=None,
    client_ip: str | None = None,
) -> None:
    """Revoke refresh token in blacklist and record AUTH_LOGOUT audit log."""
    revoked_user_id = (
        refresh_token_store.revoke(raw_refresh_token)
        if raw_refresh_token
        else None
    )
    resolved_actor = actor_id or revoked_user_id
    record_audit_log(
        db,
        action="AUTH_LOGOUT",
        entity_type="users" if resolved_actor else "auth",
        entity_id=resolved_actor or NIL_UUID,
        actor_id=resolved_actor,
        ip_address=client_ip,
        payload_diff={"refresh_token_revoked": bool(raw_refresh_token)},
    )
    await db.commit()
