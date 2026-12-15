"""External Application Integrations REST endpoints (/api/v1/integrations)."""

from __future__ import annotations

from datetime import date
from typing import Dict, List
import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.api_key_auth import require_api_key_scope
from app.core.deps import require_any_permission, require_permission
from app.db.session import get_db
from app.models.integration import ApiKey
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.integration import (
    ApiKeyCreatedResponse,
    ApiKeyCreateRequest,
    ApiKeyResponse,
    ErpProjectsSyncRequest,
    ErpProjectsSyncResult,
    ExportedTimesheetItem,
    HrisUsersSyncRequest,
    HrisUsersSyncResult,
    WebhookCreatedResponse,
    WebhookCreateRequest,
    WebhookResponse,
)
from app.services.audit_service import extract_client_ip
from app.services.integration_service import (
    create_api_key,
    export_timesheets_for_integration,
    list_api_keys,
    revoke_and_delete_api_key,
    sync_projects_from_erp,
    sync_users_from_hris,
)
from app.services.webhook_service import (
    create_webhook_subscription,
    delete_webhook_subscription,
    list_webhooks,
)


router = APIRouter(prefix="/integrations", tags=["External Integrations"])


# --- Admin: Scoped External API Keys ---
@router.get(
    "/api-keys",
    response_model=ApiResponse[List[ApiKeyResponse]],
    status_code=status.HTTP_200_OK,
    summary="List external integration API keys (prefixes & scopes only)",
)
async def read_api_keys(
    _current_user: User = Depends(
        require_any_permission("integrations:read", "integrations:manage")
    ),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[List[ApiKeyResponse]]:
    items = await list_api_keys(db)
    return ApiResponse(data=items, meta={"total": len(items)})


@router.post(
    "/api-keys",
    response_model=ApiResponse[ApiKeyCreatedResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a scoped external API key (raw key shown ONCE; SHA-256 stored in DB)",
)
async def post_api_key(
    payload: ApiKeyCreateRequest,
    request: Request,
    current_user: User = Depends(require_permission("integrations:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[ApiKeyCreatedResponse]:
    created = await create_api_key(
        db,
        payload,
        actor=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=created)


@router.delete(
    "/api-keys/{key_id}",
    response_model=ApiResponse[Dict[str, object]],
    status_code=status.HTTP_200_OK,
    summary="Revoke and delete an external API key",
)
async def delete_api_key(
    key_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_permission("integrations:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[Dict[str, object]]:
    deleted = await revoke_and_delete_api_key(
        db,
        key_id,
        actor=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=deleted)


# --- Admin: Outbound Webhook Subscriptions ---
@router.get(
    "/webhooks",
    response_model=ApiResponse[List[WebhookResponse]],
    status_code=status.HTTP_200_OK,
    summary="List registered outbound webhook subscriptions",
)
async def read_webhooks(
    _current_user: User = Depends(
        require_any_permission("integrations:read", "integrations:manage")
    ),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[List[WebhookResponse]]:
    items = await list_webhooks(db)
    return ApiResponse(data=items, meta={"total": len(items)})


@router.post(
    "/webhooks",
    response_model=ApiResponse[WebhookCreatedResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Register an outbound HMAC-SHA256 signed webhook subscription",
)
async def post_webhook(
    payload: WebhookCreateRequest,
    request: Request,
    current_user: User = Depends(require_permission("integrations:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[WebhookCreatedResponse]:
    created = await create_webhook_subscription(
        db,
        payload,
        actor=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=created)


@router.delete(
    "/webhooks/{webhook_id}",
    response_model=ApiResponse[Dict[str, object]],
    status_code=status.HTTP_200_OK,
    summary="Delete an outbound webhook subscription",
)
async def remove_webhook(
    webhook_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_permission("integrations:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[Dict[str, object]]:
    deleted = await delete_webhook_subscription(
        db,
        webhook_id,
        actor=current_user,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=deleted)


# --- Inbound Scoped X-API-Key Endpoints ---
@router.get(
    "/timesheets",
    response_model=ApiResponse[List[ExportedTimesheetItem]],
    status_code=status.HTTP_200_OK,
    summary="Export approved/filtered timesheets via X-API-Key (`timesheets:read`)",
)
async def export_timesheets_endpoint(
    ts_status: str = Query(default="APPROVED", alias="status"),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    employee_code: str | None = Query(default=None),
    _api_key: ApiKey = Depends(require_api_key_scope("timesheets:read")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[List[ExportedTimesheetItem]]:
    items = await export_timesheets_for_integration(
        db,
        status_filter=ts_status,
        from_date=from_date,
        to_date=to_date,
        employee_code=employee_code,
    )
    return ApiResponse(data=items, meta={"total": len(items)})


@router.post(
    "/sync/users",
    response_model=ApiResponse[HrisUsersSyncResult],
    status_code=status.HTTP_200_OK,
    summary="Synchronize employee directory from external HRIS via X-API-Key (`users:sync`)",
)
async def post_sync_users(
    payload: HrisUsersSyncRequest,
    request: Request,
    api_key: ApiKey = Depends(require_api_key_scope("users:sync")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[HrisUsersSyncResult]:
    result = await sync_users_from_hris(
        db,
        payload,
        api_key=api_key,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=result)


@router.post(
    "/sync/projects",
    response_model=ApiResponse[ErpProjectsSyncResult],
    status_code=status.HTTP_200_OK,
    summary="Import/update project codes from external ERP via X-API-Key (`projects:sync`)",
)
async def post_sync_projects(
    payload: ErpProjectsSyncRequest,
    request: Request,
    api_key: ApiKey = Depends(require_api_key_scope("projects:sync")),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[ErpProjectsSyncResult]:
    result = await sync_projects_from_erp(
        db,
        payload,
        api_key=api_key,
        client_ip=extract_client_ip(request),
    )
    return ApiResponse(data=result)
