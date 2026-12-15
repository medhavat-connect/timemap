"""Versioned API v1 router aggregator."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.approvals import router as approvals_router
from app.api.v1.auth import router as auth_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.holidays import router as holidays_router
from app.api.v1.integrations import router as integrations_router
from app.api.v1.leaves import router as leaves_router
from app.api.v1.license import router as license_router
from app.api.v1.projects import router as projects_router
from app.api.v1.roles import router as roles_router
from app.api.v1.settings import router as settings_router
from app.api.v1.setup import router as setup_router
from app.api.v1.timesheets import router as timesheets_router
from app.api.v1.users import router as users_router
from app.core.config import get_settings
from app.core.deps import bearer_scheme, get_current_user
from app.db.session import get_db

api_v1_router = APIRouter(prefix="/api/v1")


@api_v1_router.get("/health", tags=["Health"])
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


async def _enforce_docs_admin_if_production(
    credentials: HTTPAuthorizationCredentials | None,
    db: AsyncSession,
) -> None:
    """INTEGRATIONS.md §3: Protect `/api/v1/docs` by Admin login in production."""
    settings = get_settings()
    if settings.APP_ENV.lower() != "production":
        return
    user = await get_current_user(credentials=credentials, db=db)
    role_perms = set(user.role.permissions if user.role else [])
    is_admin = (
        user.is_super_admin
        or "*" in role_perms
        or "integrations:manage" in role_perms
        or "users:manage" in role_perms
    )
    if not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "FORBIDDEN_INSUFFICIENT_PERMISSIONS",
                "detail": "Administrator authentication required for production API docs.",
            },
        )


@api_v1_router.get("/openapi.json", include_in_schema=False)
async def api_v1_openapi(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    await _enforce_docs_admin_if_production(credentials, db)
    return JSONResponse(request.app.openapi())


@api_v1_router.get("/docs", include_in_schema=False)
async def api_v1_swagger_docs(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    await _enforce_docs_admin_if_production(credentials, db)
    return get_swagger_ui_html(
        openapi_url="/api/v1/openapi.json",
        title="Timemap Integration API Docs — Medhavat Technologies",
    )


api_v1_router.include_router(setup_router)
api_v1_router.include_router(license_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(roles_router)
api_v1_router.include_router(users_router)
api_v1_router.include_router(settings_router)
api_v1_router.include_router(projects_router)
api_v1_router.include_router(timesheets_router)
api_v1_router.include_router(approvals_router)
api_v1_router.include_router(leaves_router)
api_v1_router.include_router(holidays_router)
api_v1_router.include_router(dashboard_router)
api_v1_router.include_router(integrations_router)
