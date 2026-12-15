"""Authentication REST endpoints (/api/v1/auth)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import bearer_scheme, get_current_user
from app.core.security import (
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    REFRESH_COOKIE_NAME,
    clear_refresh_cookie,
    decode_access_token,
    set_refresh_cookie,
    verify_csrf_double_submit,
)
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AuthenticatedUserProfile,
    AuthTokenData,
    LoginRequest,
    LogoutData,
)
from app.schemas.common import ApiResponse
from app.services.audit_service import extract_client_ip
from app.services.auth_service import (
    authenticate_user,
    build_user_profile,
    logout_session,
    rotate_session_tokens,
)


router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/login",
    response_model=ApiResponse[AuthTokenData],
    status_code=status.HTTP_200_OK,
    summary="Authenticate email/password, issue 15-min JWT and HttpOnly refresh cookie",
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[AuthTokenData]:
    token_data, raw_refresh = await authenticate_user(
        db,
        payload,
        client_ip=extract_client_ip(request),
    )
    set_refresh_cookie(response, raw_refresh)
    return ApiResponse(data=token_data)


@router.post(
    "/refresh",
    response_model=ApiResponse[AuthTokenData],
    status_code=status.HTTP_200_OK,
    summary="Rotate HttpOnly refresh cookie and issue a fresh 15-min access token",
)
async def refresh(
    request: Request,
    response: Response,
    refresh_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    csrf_cookie: str | None = Cookie(default=None, alias=CSRF_COOKIE_NAME),
    x_csrf_token: str | None = Header(default=None, alias=CSRF_HEADER_NAME),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[AuthTokenData]:
    if refresh_cookie is not None and not verify_csrf_double_submit(
        csrf_cookie, x_csrf_token
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "CSRF_VALIDATION_FAILED",
                "detail": "Missing or invalid double-submit CSRF token.",
            },
        )
    try:
        token_data, new_raw_refresh = await rotate_session_tokens(
            db,
            refresh_cookie,
            client_ip=extract_client_ip(request),
        )
    except Exception:
        clear_refresh_cookie(response)
        raise

    set_refresh_cookie(response, new_raw_refresh)
    return ApiResponse(data=token_data)


@router.post(
    "/logout",
    response_model=ApiResponse[LogoutData],
    status_code=status.HTTP_200_OK,
    summary="Blacklist refresh token and clear refresh cookie",
)
async def logout(
    request: Request,
    response: Response,
    refresh_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    csrf_cookie: str | None = Cookie(default=None, alias=CSRF_COOKIE_NAME),
    x_csrf_token: str | None = Header(default=None, alias=CSRF_HEADER_NAME),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[LogoutData]:
    if refresh_cookie is not None and not verify_csrf_double_submit(
        csrf_cookie, x_csrf_token
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "CSRF_VALIDATION_FAILED",
                "detail": "Missing or invalid double-submit CSRF token.",
            },
        )
    actor_id: uuid.UUID | None = None
    if credentials and credentials.scheme.lower() == "bearer":
        decoded = decode_access_token(credentials.credentials)
        if decoded and decoded.get("sub"):
            try:
                actor_id = uuid.UUID(str(decoded["sub"]))
            except ValueError:
                actor_id = None

    await logout_session(
        db,
        refresh_cookie,
        actor_id=actor_id,
        client_ip=extract_client_ip(request),
    )
    clear_refresh_cookie(response)
    return ApiResponse(data=LogoutData(logged_out=True))


@router.get(
    "/me",
    response_model=ApiResponse[AuthenticatedUserProfile],
    status_code=status.HTTP_200_OK,
    summary="Return the authenticated user's profile and active permissions",
)
async def read_current_user(
    current_user: User = Depends(get_current_user),
) -> ApiResponse[AuthenticatedUserProfile]:
    return ApiResponse(data=build_user_profile(current_user))
