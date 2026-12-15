"""First-run Setup & License Activation REST API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.setup import (
    SetupInitializeRequest,
    SetupInitializeResponse,
    SetupStatusResponse,
)
from app.services.setup_service import get_setup_status, initialize_system

router = APIRouter(prefix="/setup", tags=["Setup & Licensing"])


@router.get(
    "/status",
    response_model=SetupStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Check Timemap initialization and subscription status",
)
async def read_setup_status(
    db: AsyncSession = Depends(get_db),
) -> SetupStatusResponse:
    return await get_setup_status(db)


@router.post(
    "/initialize",
    response_model=SetupInitializeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Initialize Timemap with a Medhavat subscription key and initial Super Admin",
)
async def run_setup_initialize(
    payload: SetupInitializeRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> SetupInitializeResponse:
    forwarded_for = request.headers.get("x-forwarded-for")
    client_ip = (
        forwarded_for.split(",")[0].strip()
        if forwarded_for
        else (request.client.host if request.client else None)
    )
    request_host = request.headers.get("host")
    return await initialize_system(
        db,
        payload,
        request_host=request_host,
        client_ip=client_ip,
    )
