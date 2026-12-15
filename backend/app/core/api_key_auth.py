"""Scoped External API Key (`X-API-Key: mlk_live_<32_chars>`) generation and SHA-256 verification."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import string
from typing import Callable

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utcnow_naive
from app.db.session import get_db
from app.models.integration import ApiKey


API_KEY_LIVE_PREFIX = "mlk_live_"
API_KEY_RANDOM_LENGTH = 32
_ALPHABET = string.ascii_letters + string.digits


def hash_api_key_sha256(raw_key: str) -> str:
    """Compute hex-encoded SHA-256 hash of a raw API key."""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_scoped_api_key() -> tuple[str, str, str]:
    """Generate (raw_key, key_prefix_12_chars, sha256_key_hash).

    Format per INTEGRATIONS.md §1: `mlk_live_<32_random_chars>`.
    `key_prefix` stores the first 12 characters (`mlk_live_XXX`) fitting VARCHAR(12).
    """
    random_tail = "".join(
        secrets.choice(_ALPHABET) for _ in range(API_KEY_RANDOM_LENGTH)
    )
    raw_key = f"{API_KEY_LIVE_PREFIX}{random_tail}"
    key_prefix = raw_key[:12]
    key_hash = hash_api_key_sha256(raw_key)
    return raw_key, key_prefix, key_hash


async def verify_api_key_and_scope(
    db: AsyncSession,
    raw_api_key: str | None,
    required_scope: str,
) -> ApiKey:
    """Authenticate an `X-API-Key` header using SHA-256 constant-time matching and check scope."""
    if not raw_api_key or not raw_api_key.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "API_KEY_MISSING",
                "detail": "Missing X-API-Key header.",
            },
        )

    cleaned = raw_api_key.strip()
    if (
        not cleaned.startswith(API_KEY_LIVE_PREFIX)
        or len(cleaned) != len(API_KEY_LIVE_PREFIX) + API_KEY_RANDOM_LENGTH
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "API_KEY_INVALID",
                "detail": "Malformed or invalid API key.",
            },
        )

    prefix = cleaned[:12]
    computed_hash = hash_api_key_sha256(cleaned)

    candidates = (
        await db.execute(
            select(ApiKey).where(
                ApiKey.key_prefix == prefix,
                ApiKey.is_active.is_(True),
            )
        )
    ).scalars().all()

    matched_key: ApiKey | None = None
    for candidate in candidates:
        if hmac.compare_digest(candidate.key_hash, computed_hash):
            matched_key = candidate
            break

    if matched_key is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "API_KEY_INVALID",
                "detail": "Invalid or revoked API key.",
            },
        )

    scopes = matched_key.scopes if isinstance(matched_key.scopes, list) else []
    if required_scope not in scopes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "API_KEY_INSUFFICIENT_SCOPE",
                "detail": f"API key lacks required scope '{required_scope}'.",
                "required_scope": required_scope,
            },
        )

    matched_key.last_used_at = utcnow_naive()
    await db.commit()
    await db.refresh(matched_key)
    return matched_key


def require_api_key_scope(required_scope: str) -> Callable[..., ApiKey]:
    """FastAPI dependency enforcing a scoped `X-API-Key` header."""

    async def dependency(
        x_api_key: str | None = Header(default=None, alias="X-API-Key"),
        db: AsyncSession = Depends(get_db),
    ) -> ApiKey:
        return await verify_api_key_and_scope(db, x_api_key, required_scope)

    return dependency
