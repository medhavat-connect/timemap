"""FastAPI License Verification Middleware and Seat-Limit Guards."""

from __future__ import annotations

from typing import Callable, Set

from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings
from app.core.license import (
    LicenseError,
    VerifiedLicense,
    is_host_allowed,
    normalize_host,
    verify_license_key,
)
from app.core.security import decode_access_token_unverified_or_verified
from app.db.session import get_db, get_session_factory
from app.models.system import SystemLicense
from app.models.user import User


EXEMPT_EXACT_PATHS: Set[str] = {
    "/",
    "/health",
    "/api/v1/health",
    "/api/v1/setup/status",
    "/api/v1/setup/initialize",
    "/docs",
    "/redoc",
    "/openapi.json",
}

AUTH_BOOTSTRAP_PATHS: Set[str] = {
    "/api/v1/auth/login",
    "/api/v1/auth/refresh",
    "/api/v1/auth/logout",
}

USER_CREATION_PATHS: Set[str] = {
    "/api/v1/users",
    "/api/v1/users/",
}


def _request_has_admin_privilege(request: Request) -> bool:
    """Inspect Bearer JWT (if present) to determine if caller is Super Admin or Admin."""
    auth_header = request.headers.get("authorization") or ""
    if not auth_header.lower().startswith("bearer "):
        return False

    token = auth_header[7:].strip()
    if not token:
        return False

    payload = decode_access_token_unverified_or_verified(token)
    if not payload:
        return False

    if payload.get("is_super_admin") is True:
        return True

    role_name = str(payload.get("role") or "").upper()
    if role_name in {"SUPER_ADMIN", "SUPER ADMIN", "ADMIN"}:
        return True

    permissions = payload.get("permissions")
    if isinstance(permissions, list) and (
        "license:manage" in permissions or "*" in permissions
    ):
        return True

    return False


class LicenseVerificationMiddleware(BaseHTTPMiddleware):
    """Enforces Medhavat Ed25519 license signature, host binding, expiry/grace, and seat limits."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        if request.method == "OPTIONS":
            return await call_next(request)

        path = request.url.path
        if path in EXEMPT_EXACT_PATHS or not path.startswith("/api/"):
            return await call_next(request)

        settings = get_settings()
        session_factory = get_session_factory()

        async with session_factory() as session:
            license_result = await session.execute(
                select(SystemLicense).order_by(SystemLicense.activated_at.desc()).limit(1)
            )
            db_license = license_result.scalar_one_or_none()

            if db_license is None:
                return JSONResponse(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    content={
                        "code": "SETUP_REQUIRED",
                        "detail": "System is not initialized. Complete /setup first.",
                    },
                )

            request_host = normalize_host(request.headers.get("host"))
            configured_host = settings.configured_host
            hosts_to_verify = [h for h in {request_host, configured_host} if h]

            try:
                verified = verify_license_key(
                    db_license.license_key,
                    settings.normalized_public_key_pem,
                    expected_hosts=hosts_to_verify,
                    grace_days=settings.LICENSE_GRACE_DAYS,
                )
            except LicenseError as exc:
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={
                        "code": exc.code,
                        "detail": exc.message,
                    },
                )

            # Enforce persisted bound_host consistency in addition to signed claim
            if db_license.bound_host:
                for candidate_host in hosts_to_verify:
                    if not is_host_allowed(db_license.bound_host, candidate_host):
                        return JSONResponse(
                            status_code=status.HTTP_403_FORBIDDEN,
                            content={
                                "code": "LICENSE_HOST_MISMATCH",
                                "detail": (
                                    f"License is bound to '{db_license.bound_host}' "
                                    f"and is not authorized for host '{candidate_host}'."
                                ),
                            },
                        )

            # Synchronize status transition in DB if clock crossed into GRACE or EXPIRED
            if db_license.status != verified.status:
                db_license.status = verified.status
                await session.commit()

            count_result = await session.execute(
                select(func.count(User.id)).where(User.is_active.is_(True))
            )
            active_user_count = int(count_result.scalar_one() or 0)

        max_users = verified.claims.max_users
        request.state.verified_license = verified
        request.state.license_status = verified.status
        request.state.active_user_count = active_user_count
        request.state.max_users = max_users

        # Hard seat-limit enforcement on new user creation (POST /api/v1/users)
        if request.method == "POST" and path in USER_CREATION_PATHS:
            if active_user_count >= max_users:
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={
                        "code": "LICENSE_SEAT_LIMIT_REACHED",
                        "detail": (
                            f"Active user seat limit reached ({active_user_count}/{max_users}). "
                            "Contact Medhavat Technologies to expand your subscription."
                        ),
                    },
                )

        # Expiry or seat-overage enforcement: non-admin users see Subscription Renewal Required,
        # while Super Admin / Admin (and login endpoint for admin sign-in) retain access.
        is_expired = verified.status == "EXPIRED"
        is_over_seat_cap = active_user_count > max_users
        if (is_expired or is_over_seat_cap) and path not in AUTH_BOOTSTRAP_PATHS:
            if not _request_has_admin_privilege(request):
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={
                        "code": "SUBSCRIPTION_RENEWAL_REQUIRED",
                        "detail": "Subscription Renewal Required",
                        "license_status": verified.status,
                        "active_users": active_user_count,
                        "max_users": max_users,
                    },
                )

        response = await call_next(request)
        response.headers["X-Timemap-License-Status"] = verified.status
        return response


async def require_available_seat(
    db: AsyncSession = Depends(get_db),
) -> VerifiedLicense:
    """Injectable FastAPI dependency for Phase 2 `POST /api/v1/users` seat enforcement."""
    settings = get_settings()
    license_result = await db.execute(
        select(SystemLicense).order_by(SystemLicense.activated_at.desc()).limit(1)
    )
    db_license = license_result.scalar_one_or_none()
    if db_license is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="System setup and license activation required.",
        )

    try:
        verified = verify_license_key(
            db_license.license_key,
            settings.normalized_public_key_pem,
            grace_days=settings.LICENSE_GRACE_DAYS,
        )
    except LicenseError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": exc.code, "detail": exc.message},
        ) from exc

    count_result = await db.execute(
        select(func.count(User.id)).where(User.is_active.is_(True))
    )
    active_user_count = int(count_result.scalar_one() or 0)
    if active_user_count >= verified.claims.max_users:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "LICENSE_SEAT_LIMIT_REACHED",
                "detail": (
                    f"Active user seat limit reached ({active_user_count}/{verified.claims.max_users})."
                ),
            },
        )
    return verified
