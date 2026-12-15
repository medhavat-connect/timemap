"""Argon2id password hashing, 15-min JWT access tokens, and opaque refresh token rotation/blacklist."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from threading import Lock
from typing import Any, Dict, List
import uuid

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Response
import jwt

from app.core.config import get_settings


# AUTHENTICATION_AND_SECURITY.md §1: Argon2id (memory_cost=65536, time_cost=3, parallelism=4)
_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    type=Type.ID,
)

ACCESS_TOKEN_TTL_MINUTES = 15
ACCESS_TOKEN_TTL_SECONDS = ACCESS_TOKEN_TTL_MINUTES * 60

REFRESH_TOKEN_TTL_DAYS = 7
REFRESH_TOKEN_TTL_SECONDS = REFRESH_TOKEN_TTL_DAYS * 24 * 60 * 60
REFRESH_COOKIE_NAME = "timemap_refresh_token"
REFRESH_COOKIE_PATH = "/api/v1/auth"
CSRF_COOKIE_NAME = "timemap_csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id (m=65536, t=3, p=4)."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """Check if an existing Argon2id hash uses outdated cost parameters."""
    try:
        return _password_hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False


def create_access_token(
    *,
    user_id: uuid.UUID,
    email: str,
    role_name: str,
    role_id: uuid.UUID,
    is_super_admin: bool,
    permissions: List[str],
    now: datetime | None = None,
    ttl_seconds: int = ACCESS_TOKEN_TTL_SECONDS,
) -> str:
    """Issue a short-lived (15-min) HS256 JWT access token."""
    settings = get_settings()
    issued_at = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    expires_at = issued_at + timedelta(seconds=ttl_seconds)

    payload: Dict[str, Any] = {
        "sub": str(user_id),
        "email": email,
        "role": role_name,
        "role_id": str(role_id),
        "is_super_admin": is_super_admin,
        "permissions": list(permissions),
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm="HS256")


def decode_access_token(token: str) -> Dict[str, Any] | None:
    """Verify and decode a 15-minute access JWT."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=["HS256"],
        )
        if not isinstance(payload, dict):
            return None
        token_type = payload.get("type")
        if token_type is not None and token_type != "access":
            return None
        return payload
    except jwt.PyJWTError:
        return None


def decode_access_token_unverified_or_verified(token: str) -> Dict[str, Any] | None:
    """Verify and decode an application Bearer JWT using JWT_SECRET_KEY (used by LicenseVerificationMiddleware)."""
    return decode_access_token(token)


def _hash_opaque_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


@dataclass
class RefreshTokenRecord:
    """Metadata for an issued opaque 7-day refresh token."""

    token_hash: str
    user_id: uuid.UUID
    family_id: str
    issued_at: datetime
    expires_at: datetime
    rotated: bool = False
    revoked: bool = False


class RefreshTokenValidationError(Exception):
    """Raised when a refresh token is missing, expired, blacklisted, or replayed."""

    def __init__(self, message: str, *, code: str = "AUTH_REFRESH_INVALID") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class RefreshTokenStore:
    """In-memory opaque refresh token store with atomic rotation, family replay protection, and blacklist."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._records: Dict[str, RefreshTokenRecord] = {}
        self._blacklist: set[str] = set()

    def issue(
        self,
        user_id: uuid.UUID,
        *,
        family_id: str | None = None,
        now: datetime | None = None,
        ttl_seconds: int = REFRESH_TOKEN_TTL_SECONDS,
    ) -> str:
        raw_token = secrets.token_urlsafe(48)
        token_hash = _hash_opaque_token(raw_token)
        current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        record = RefreshTokenRecord(
            token_hash=token_hash,
            user_id=user_id,
            family_id=family_id or uuid.uuid4().hex,
            issued_at=current,
            expires_at=current + timedelta(seconds=ttl_seconds),
        )
        with self._lock:
            self._purge_expired_locked(current)
            self._records[token_hash] = record
        return raw_token

    def rotate(
        self,
        raw_token: str,
        *,
        now: datetime | None = None,
        ttl_seconds: int = REFRESH_TOKEN_TTL_SECONDS,
    ) -> tuple[uuid.UUID, str]:
        """Validate old opaque refresh token, blacklist it, and return (user_id, new_raw_token)."""
        if not raw_token or not raw_token.strip():
            raise RefreshTokenValidationError("Refresh token is missing.")

        token_hash = _hash_opaque_token(raw_token.strip())
        current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)

        with self._lock:
            record = self._records.get(token_hash)
            if record is None:
                if token_hash in self._blacklist:
                    raise RefreshTokenValidationError(
                        "Refresh token has been revoked.",
                        code="AUTH_REFRESH_REVOKED",
                    )
                raise RefreshTokenValidationError("Invalid refresh token.")

            # Token reuse detection: if an already-rotated token is replayed, revoke the entire token family!
            if record.rotated:
                self._revoke_family_locked(record.family_id)
                raise RefreshTokenValidationError(
                    "Rotated refresh token replay detected; session family revoked.",
                    code="AUTH_REFRESH_REPLAY_DETECTED",
                )

            if record.revoked or token_hash in self._blacklist:
                raise RefreshTokenValidationError(
                    "Refresh token has been revoked.",
                    code="AUTH_REFRESH_REVOKED",
                )

            if current >= record.expires_at:
                record.revoked = True
                self._blacklist.add(token_hash)
                raise RefreshTokenValidationError(
                    "Refresh token has expired.",
                    code="AUTH_REFRESH_EXPIRED",
                )

            # Mark current token rotated & blacklisted, then mint replacement in same family
            record.rotated = True
            record.revoked = True
            self._blacklist.add(token_hash)

            new_raw = secrets.token_urlsafe(48)
            new_hash = _hash_opaque_token(new_raw)
            self._records[new_hash] = RefreshTokenRecord(
                token_hash=new_hash,
                user_id=record.user_id,
                family_id=record.family_id,
                issued_at=current,
                expires_at=current + timedelta(seconds=ttl_seconds),
            )
            return record.user_id, new_raw

    def revoke(self, raw_token: str) -> uuid.UUID | None:
        """Explicitly blacklist a refresh token on logout and return its user_id if known."""
        if not raw_token or not raw_token.strip():
            return None
        token_hash = _hash_opaque_token(raw_token.strip())
        with self._lock:
            self._blacklist.add(token_hash)
            record = self._records.get(token_hash)
            if record is not None:
                record.revoked = True
                return record.user_id
            return None

    def revoke_all_for_user(self, user_id: uuid.UUID) -> int:
        """Revoke all active refresh tokens belonging to a user (on deactivation or password change)."""
        revoked_count = 0
        with self._lock:
            for token_hash, rec in self._records.items():
                if rec.user_id == user_id and not rec.revoked:
                    rec.revoked = True
                    self._blacklist.add(token_hash)
                    revoked_count += 1
        return revoked_count

    def is_blacklisted(self, raw_token: str) -> bool:
        token_hash = _hash_opaque_token(raw_token.strip())
        with self._lock:
            return token_hash in self._blacklist

    def clear(self) -> None:
        """Reset all stored tokens (for isolated tests)."""
        with self._lock:
            self._records.clear()
            self._blacklist.clear()

    def _revoke_family_locked(self, family_id: str) -> None:
        for token_hash, rec in self._records.items():
            if rec.family_id == family_id:
                rec.revoked = True
                self._blacklist.add(token_hash)

    def _purge_expired_locked(self, current: datetime) -> None:
        expired_hashes = [
            h
            for h, rec in self._records.items()
            if current >= rec.expires_at + timedelta(days=1)
        ]
        for h in expired_hashes:
            self._records.pop(h, None)
            self._blacklist.discard(h)


refresh_token_store = RefreshTokenStore()


def generate_csrf_token() -> str:
    """Generate an HMAC-SHA256 signed double-submit CSRF token bound to CSRF_SECRET_KEY."""
    settings = get_settings()
    nonce = secrets.token_urlsafe(24)
    sig = hmac.new(
        settings.CSRF_SECRET_KEY.encode("utf-8"),
        nonce.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return f"{nonce}.{sig}"


def verify_csrf_double_submit(
    cookie_token: str | None, header_token: str | None
) -> bool:
    """Verify double-submit CSRF cookie matches X-CSRF-Token header and carries valid HMAC."""
    if not cookie_token or not header_token:
        return False
    c_val = cookie_token.strip()
    h_val = header_token.strip()
    if not hmac.compare_digest(c_val, h_val):
        return False
    if "." not in c_val:
        return False
    nonce, sig = c_val.split(".", 1)
    settings = get_settings()
    expected_sig = hmac.new(
        settings.CSRF_SECRET_KEY.encode("utf-8"),
        nonce.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(sig, expected_sig)


def set_refresh_cookie(response: Response, raw_refresh_token: str) -> str:
    """Attach 7-day HttpOnly, Secure, SameSite=Strict refresh cookie and double-submit CSRF cookie."""
    csrf_token = generate_csrf_token()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_refresh_token,
        max_age=REFRESH_TOKEN_TTL_SECONDS,
        expires=REFRESH_TOKEN_TTL_SECONDS,
        path=REFRESH_COOKIE_PATH,
        secure=True,
        httponly=True,
        samesite="strict",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=REFRESH_TOKEN_TTL_SECONDS,
        expires=REFRESH_TOKEN_TTL_SECONDS,
        path="/",
        secure=True,
        httponly=False,
        samesite="strict",
    )
    return csrf_token


def clear_refresh_cookie(response: Response) -> None:
    """Clear the refresh and CSRF cookies while preserving Secure/SameSite attributes."""
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        secure=True,
        httponly=True,
        samesite="strict",
    )
    response.delete_cookie(
        key=CSRF_COOKIE_NAME,
        path="/",
        secure=True,
        httponly=False,
        samesite="strict",
    )
