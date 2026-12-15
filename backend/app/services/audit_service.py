"""Immutable security & compliance audit logging service."""

from __future__ import annotations

from typing import Any, Dict
import uuid

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utcnow_naive
from app.models.integration import AuditLog


# Zero-UUID sentinel used when an entity_id is not associated with a specific DB row (e.g. unknown-email failed login)
NIL_UUID = uuid.UUID("00000000-0000-0000-0000-000000000000")


def extract_client_ip(request: Request | None) -> str | None:
    """Extract originating client IP from X-Forwarded-For or socket address."""
    if request is None:
        return None
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()[:45]
    if request.client and request.client.host:
        return request.client.host[:45]
    return None


def record_audit_log(
    db: AsyncSession,
    *,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | None = None,
    actor_id: uuid.UUID | None = None,
    ip_address: str | None = None,
    payload_diff: Dict[str, Any] | None = None,
) -> AuditLog:
    """Stage an immutable AuditLog entry in the active DB session."""
    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id or NIL_UUID,
        ip_address=ip_address,
        payload_diff=payload_diff or {},
        created_at=utcnow_naive(),
    )
    db.add(entry)
    return entry
