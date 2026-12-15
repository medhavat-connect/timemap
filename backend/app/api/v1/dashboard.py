"""Dashboard & Analytics REST endpoint (/api/v1/dashboard/summary)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.dashboard import DashboardSummaryResponse
from app.services.dashboard_service import get_dashboard_summary


router = APIRouter(prefix="/dashboard", tags=["Dashboard & Analytics"])


@router.get(
    "/summary",
    response_model=ApiResponse[DashboardSummaryResponse],
    status_code=status.HTTP_200_OK,
    summary="Return KPI cards, daily logged-vs-target bar chart, upcoming holidays, and recent timesheets",
)
async def read_dashboard_summary(
    period: str = Query(
        default="current",
        description="'current' or an ISO date (YYYY-MM-DD)",
    ),
    week_start: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[DashboardSummaryResponse]:
    summary = await get_dashboard_summary(
        db,
        current_user=current_user,
        period=period,
        week_start=week_start,
    )
    return ApiResponse(data=summary)
