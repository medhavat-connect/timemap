"""Outbound Webhook Dispatcher with Fernet secret storage, HMAC-SHA256 signing, and 1m/5m/30m exponential backoff."""

from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import hmac
import json
import secrets
from typing import Any, Awaitable, Callable, Dict, List
import uuid

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, status
import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.integration import WebhookSubscription
from app.models.user import User
from app.schemas.integration import (
    WebhookCreatedResponse,
    WebhookCreateRequest,
    WebhookResponse,
)
from app.services.audit_service import record_audit_log


# INTEGRATIONS.md §2: Exponential backoff retry (1m, 5m, 30m) up to 3 attempts on non-2xx responses
WEBHOOK_RETRY_DELAYS_SECONDS: tuple[int, int, int] = (60, 300, 1800)
SECRET_ENCRYPTION_PREFIX = "enc:v1:"


def _build_fernet() -> Fernet:
    """Derive a 32-byte URL-safe base64 Fernet key from JWT_SECRET_KEY."""
    settings = get_settings()
    digest = hashlib.sha256(
        f"timemap-webhook-secret:{settings.JWT_SECRET_KEY}".encode("utf-8")
    ).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_webhook_secret(raw_secret: str) -> str:
    """Encrypt webhook signing secret for at-rest storage in `webhook_subscriptions.secret_hash`."""
    token = _build_fernet().encrypt(raw_secret.encode("utf-8")).decode("ascii")
    return f"{SECRET_ENCRYPTION_PREFIX}{token}"


def decrypt_webhook_secret(stored_value: str) -> str:
    """Decrypt stored webhook signing secret in memory for HMAC-SHA256 payload signing."""
    if not stored_value.startswith(SECRET_ENCRYPTION_PREFIX):
        raise ValueError("Stored webhook secret lacks encryption header.")
    token = stored_value[len(SECRET_ENCRYPTION_PREFIX) :].encode("ascii")
    try:
        return _build_fernet().decrypt(token).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt webhook signing secret.") from exc


def compute_webhook_hmac_signature(secret: str, raw_body: bytes) -> str:
    """Return `sha256=<hmac_hex>` signature per INTEGRATIONS.md §2."""
    mac = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return f"sha256={mac}"


def verify_webhook_hmac_signature(
    secret: str, raw_body: bytes, signature_header: str
) -> bool:
    """Constant-time verification helper for `X-Timemap-Signature: sha256=<hmac_hex>`."""
    expected = compute_webhook_hmac_signature(secret, raw_body)
    return hmac.compare_digest(expected, signature_header.strip())


@dataclass
class WebhookDeliveryAttemptResult:
    """Outcome of delivering an event payload to one WebhookSubscription."""

    subscription_id: uuid.UUID
    event_type: str
    target_url: str
    delivery_id: str
    succeeded: bool
    attempts_made: int
    last_status_code: int | None = None
    backoff_delays_used: List[int] = field(default_factory=list)
    error: str | None = None


class WebhookDispatcher:
    """Dispatches signed outbound webhooks with configurable HTTP transport and sleep hook."""

    def __init__(self) -> None:
        self._transport: httpx.AsyncBaseTransport | None = None
        self._sleep_fn: Callable[[float], Awaitable[None]] = asyncio.sleep
        self._retry_delays: tuple[int, ...] = WEBHOOK_RETRY_DELAYS_SECONDS
        self._delivery_history: List[WebhookDeliveryAttemptResult] = []
        self._pending_tasks: set[asyncio.Task[Any]] = set()

    def configure(
        self,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep_fn: Callable[[float], Awaitable[None]] | None = None,
        retry_delays: tuple[int, ...] | None = None,
    ) -> None:
        """Configure custom HTTP transport or async sleep callback (for deterministic testing)."""
        self._transport = transport
        if sleep_fn is not None:
            self._sleep_fn = sleep_fn
        if retry_delays is not None:
            self._retry_delays = retry_delays

    def reset(self) -> None:
        """Reset test overrides and clear recorded delivery history."""
        self._transport = None
        self._sleep_fn = asyncio.sleep
        self._retry_delays = WEBHOOK_RETRY_DELAYS_SECONDS
        self._delivery_history.clear()

    @property
    def delivery_history(self) -> List[WebhookDeliveryAttemptResult]:
        return list(self._delivery_history)

    async def flush_background_tasks(self) -> None:
        """Await any in-flight background webhook tasks."""
        if self._pending_tasks:
            await asyncio.gather(*list(self._pending_tasks), return_exceptions=True)

    async def deliver_single(
        self,
        *,
        subscription_id: uuid.UUID,
        event_type: str,
        target_url: str,
        secret: str,
        event_data: Dict[str, Any],
    ) -> WebhookDeliveryAttemptResult:
        """Send signed POST request with initial try + up to 3 exponential backoff retries (1m, 5m, 30m)."""
        delivery_id = str(uuid.uuid4())
        timestamp_iso = datetime.now(timezone.utc).isoformat()
        envelope = {
            "delivery_id": delivery_id,
            "event": event_type,
            "timestamp": timestamp_iso,
            "data": event_data,
        }
        raw_body = json.dumps(envelope, separators=(",", ":"), sort_keys=True).encode(
            "utf-8"
        )
        signature = compute_webhook_hmac_signature(secret, raw_body)

        headers = {
            "Content-Type": "application/json",
            "User-Agent": "Timemap-Webhooks/1.0 (Medhavat Technologies)",
            "X-Timemap-Event": event_type,
            "X-Timemap-Delivery": delivery_id,
            "X-Timemap-Timestamp": timestamp_iso,
            "X-Timemap-Signature": signature,
        }

        attempts_made = 0
        last_status: int | None = None
        last_error: str | None = None
        delays_used: List[int] = []
        max_retries = len(self._retry_delays)

        async with httpx.AsyncClient(
            transport=self._transport, timeout=10.0
        ) as client:
            for retry_idx in range(max_retries + 1):
                if retry_idx > 0:
                    delay_seconds = self._retry_delays[retry_idx - 1]
                    delays_used.append(delay_seconds)
                    await self._sleep_fn(delay_seconds)

                attempts_made += 1
                try:
                    resp = await client.post(
                        target_url, content=raw_body, headers=headers
                    )
                    last_status = resp.status_code
                    if 200 <= resp.status_code < 300:
                        result = WebhookDeliveryAttemptResult(
                            subscription_id=subscription_id,
                            event_type=event_type,
                            target_url=target_url,
                            delivery_id=delivery_id,
                            succeeded=True,
                            attempts_made=attempts_made,
                            last_status_code=last_status,
                            backoff_delays_used=delays_used,
                        )
                        self._delivery_history.append(result)
                        return result
                    last_error = f"HTTP {resp.status_code}"
                except Exception as exc:
                    last_error = str(exc)

        failed_result = WebhookDeliveryAttemptResult(
            subscription_id=subscription_id,
            event_type=event_type,
            target_url=target_url,
            delivery_id=delivery_id,
            succeeded=False,
            attempts_made=attempts_made,
            last_status_code=last_status,
            backoff_delays_used=delays_used,
            error=last_error,
        )
        self._delivery_history.append(failed_result)
        return failed_result

    async def dispatch_event(
        self,
        db: AsyncSession,
        *,
        event_type: str,
        event_data: Dict[str, Any],
        background: bool = True,
    ) -> List[WebhookDeliveryAttemptResult]:
        """Load active subscriptions for `event_type` and dispatch signed webhook deliveries."""
        subs = (
            await db.execute(
                select(WebhookSubscription).where(
                    WebhookSubscription.event_type == event_type,
                    WebhookSubscription.is_active.is_(True),
                )
            )
        ).scalars().all()

        if not subs:
            return []

        prepared: List[tuple[uuid.UUID, str, str]] = []
        for sub in subs:
            try:
                raw_secret = decrypt_webhook_secret(sub.secret_hash)
            except ValueError:
                continue
            prepared.append((sub.id, sub.target_url, raw_secret))

        if not prepared:
            return []

        async def _run_all() -> List[WebhookDeliveryAttemptResult]:
            coros = [
                self.deliver_single(
                    subscription_id=sub_id,
                    event_type=event_type,
                    target_url=url,
                    secret=sec,
                    event_data=event_data,
                )
                for sub_id, url, sec in prepared
            ]
            return list(await asyncio.gather(*coros))

        if background:
            task = asyncio.create_task(_run_all())
            self._pending_tasks.add(task)
            task.add_done_callback(self._pending_tasks.discard)
            return []

        return await _run_all()


webhook_dispatcher = WebhookDispatcher()


async def list_webhooks(db: AsyncSession) -> List[WebhookResponse]:
    """List registered outbound webhook subscriptions."""
    rows = (
        await db.execute(
            select(WebhookSubscription).order_by(WebhookSubscription.event_type.asc())
        )
    ).scalars().all()
    return [WebhookResponse.model_validate(r) for r in rows]


async def create_webhook_subscription(
    db: AsyncSession,
    payload: WebhookCreateRequest,
    *,
    actor: User,
    client_ip: str | None = None,
) -> WebhookCreatedResponse:
    """Register an outbound webhook subscription and encrypt its HMAC signing secret."""
    raw_secret = (
        payload.secret.strip()
        if payload.secret
        else f"whsec_{secrets.token_urlsafe(24)}"
    )
    encrypted_secret = encrypt_webhook_secret(raw_secret)

    sub = WebhookSubscription(
        event_type=payload.event_type,
        target_url=payload.target_url,
        secret_hash=encrypted_secret,
        is_active=True,
    )
    db.add(sub)
    await db.flush()

    record_audit_log(
        db,
        actor_id=actor.id,
        action="WEBHOOK_SUBSCRIPTION_CREATED",
        entity_type="webhook_subscriptions",
        entity_id=sub.id,
        ip_address=client_ip,
        payload_diff={
            "event_type": sub.event_type,
            "target_url": sub.target_url,
            "is_active": sub.is_active,
        },
    )
    await db.commit()
    await db.refresh(sub)

    return WebhookCreatedResponse(
        id=sub.id,
        event_type=sub.event_type,
        target_url=sub.target_url,
        is_active=sub.is_active,
        secret=raw_secret,
    )


async def delete_webhook_subscription(
    db: AsyncSession,
    webhook_id: uuid.UUID,
    *,
    actor: User,
    client_ip: str | None = None,
) -> Dict[str, object]:
    """Delete an outbound webhook subscription."""
    sub = (
        await db.execute(
            select(WebhookSubscription).where(WebhookSubscription.id == webhook_id)
        )
    ).scalar_one_or_none()
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "WEBHOOK_NOT_FOUND",
                "detail": "Webhook subscription not found.",
            },
        )

    snapshot = {"event_type": sub.event_type, "target_url": sub.target_url}
    await db.delete(sub)
    record_audit_log(
        db,
        actor_id=actor.id,
        action="WEBHOOK_SUBSCRIPTION_DELETED",
        entity_type="webhook_subscriptions",
        entity_id=webhook_id,
        ip_address=client_ip,
        payload_diff=snapshot,
    )
    await db.commit()
    return {"deleted": True, "id": str(webhook_id)}
