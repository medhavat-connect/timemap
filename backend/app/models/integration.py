"""External API Keys, Webhook Subscriptions, and Audit Logs ORM models."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List
import uuid

from sqlalchemy import Boolean, Index, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UTC_DATETIME, UUID_CHAR36, utcnow_naive


class ApiKey(Base):
    """Scoped API keys for external ERP/Payroll integrations."""

    __tablename__ = "api_keys"
    __table_args__ = (Index("ix_api_keys_prefix_active", "key_prefix", "is_active"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID_CHAR36, primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(12), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    scopes: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_used_at: Mapped[datetime | None] = mapped_column(UTC_DATETIME, nullable=True)


class WebhookSubscription(Base):
    """Outbound webhook targets subscribed to Timemap lifecycle events."""

    __tablename__ = "webhook_subscriptions"
    __table_args__ = (
        Index("ix_webhook_subscriptions_event_active", "event_type", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID_CHAR36, primary_key=True, default=uuid.uuid4
    )
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    target_url: Mapped[str] = mapped_column(String(500), nullable=False)
    secret_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class AuditLog(Base):
    """Immutable security & compliance audit trail."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_entity", "entity_type", "entity_id"),
        Index("ix_audit_logs_actor_created", "actor_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID_CHAR36, primary_key=True, default=uuid.uuid4
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID_CHAR36, nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID_CHAR36, nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    payload_diff: Mapped[Dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        UTC_DATETIME, index=True, nullable=False, default=utcnow_naive
    )
