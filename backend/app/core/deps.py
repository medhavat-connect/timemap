"""FastAPI authentication and dynamic RBAC permission dependencies."""

from __future__ import annotations

from typing import Callable
import uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User


bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Authenticate Bearer 15-min JWT access token and return active User with Role loaded."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTH_TOKEN_MISSING", "detail": "Authentication required."},
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "AUTH_TOKEN_INVALID",
                "detail": "Invalid or expired access token.",
            },
            headers={"WWW-Authenticate": "Bearer"},
        )

    sub = payload.get("sub")
    try:
        user_id = uuid.UUID(str(sub))
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTH_TOKEN_INVALID", "detail": "Malformed token subject."},
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    result = await db.execute(
        select(User).options(selectinload(User.role)).where(User.id == user_id)
    )
    user = result.scalar_one_or_none()

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "AUTH_USER_INACTIVE",
                "detail": "User account is inactive or no longer exists.",
            },
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


def require_permission(permission: str) -> Callable[..., User]:
    """Enforce dynamic RBAC permission check (Super Admin bypasses automatically)."""

    async def dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.is_super_admin:
            return current_user
        role_perms = current_user.role.permissions if current_user.role else []
        if "*" not in role_perms and permission not in role_perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "FORBIDDEN_INSUFFICIENT_PERMISSIONS",
                    "detail": "Insufficient permissions",
                    "required_permission": permission,
                },
            )
        return current_user

    return dependency


def require_any_permission(*permissions: str) -> Callable[..., User]:
    """Allow access if caller is Super Admin or holds at least one of the listed permissions."""

    async def dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.is_super_admin:
            return current_user
        role_perms = set(current_user.role.permissions if current_user.role else [])
        if "*" not in role_perms and not role_perms.intersection(permissions):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "FORBIDDEN_INSUFFICIENT_PERMISSIONS",
                    "detail": "Insufficient permissions",
                    "required_any_of": list(permissions),
                },
            )
        return current_user

    return dependency
