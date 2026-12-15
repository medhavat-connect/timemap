"""Business service for reading and updating singleton SystemSettings (id=1)."""

from __future__ import annotations

from typing import Dict

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.system import SystemSettings
from app.models.user import User
from app.schemas.settings import SystemSettingsResponse, SystemSettingsUpdateRequest
from app.services.audit_service import NIL_UUID, record_audit_log


async def _get_singleton_settings(db: AsyncSession) -> SystemSettings:
    settings_row = (
        await db.execute(select(SystemSettings).where(SystemSettings.id == 1))
    ).scalar_one_or_none()
    if settings_row is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "SETUP_REQUIRED",
                "detail": "System settings are not initialized.",
            },
        )
    return settings_row


async def read_system_settings(db: AsyncSession) -> SystemSettingsResponse:
    """Return current configurable thresholds and cycle settings."""
    row = await _get_singleton_settings(db)
    return SystemSettingsResponse.model_validate(row)


async def update_system_settings(
    db: AsyncSession,
    payload: SystemSettingsUpdateRequest,
    *,
    actor: User,
    client_ip: str | None = None,
) -> SystemSettingsResponse:
    """Apply partial updates to SystemSettings(id=1) with cross-field cap validation and audit logging."""
    row = await _get_singleton_settings(db)
    fields_set = payload.model_fields_set

    effective_daily_max = (
        payload.daily_max_hours
        if ("daily_max_hours" in fields_set and payload.daily_max_hours is not None)
        else row.daily_max_hours
    )
    effective_hard_cap = (
        payload.max_daily_hard_cap
        if (
            "max_daily_hard_cap" in fields_set
            and payload.max_daily_hard_cap is not None
        )
        else row.max_daily_hard_cap
    )

    if effective_hard_cap < effective_daily_max:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "SETTINGS_INVALID_DAILY_CAP",
                "detail": (
                    f"max_daily_hard_cap ({effective_hard_cap}) must be greater than "
                    f"or equal to daily_max_hours ({effective_daily_max})."
                ),
            },
        )

    diff: Dict[str, object] = {}

    for attr in (
        "company_name",
        "cycle_type",
        "daily_max_hours",
        "weekly_target_hours",
        "overtime_allowed",
        "max_daily_hard_cap",
        "submission_deadline_day",
    ):
        if attr in fields_set:
            new_val = getattr(payload, attr)
            if new_val is not None:
                old_val = getattr(row, attr)
                if new_val != old_val:
                    diff[attr] = {
                        "old": str(old_val)
                        if hasattr(old_val, "as_tuple")
                        else old_val,
                        "new": str(new_val)
                        if hasattr(new_val, "as_tuple")
                        else new_val,
                    }
                    setattr(row, attr, new_val)

    if diff:
        record_audit_log(
            db,
            actor_id=actor.id,
            action="SETTINGS_UPDATED",
            entity_type="system_settings",
            entity_id=NIL_UUID,
            ip_address=client_ip,
            payload_diff=diff,
        )
        await db.commit()
        await db.refresh(row)

    return SystemSettingsResponse.model_validate(row)
