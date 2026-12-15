"""Ed25519 subscription license signing and verification for Medhavat Technologies."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
from typing import Any, Dict, List, Tuple

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from pydantic import BaseModel, Field, field_validator


MLK_SHORT_CODE_PATTERN = re.compile(r"^MLK-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}$")
MLK_PREFIXED_JWT_PATTERN = re.compile(
    r"^(MLK-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4})[.:]([A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)$"
)
JWT_COMPACT_PATTERN = re.compile(r"^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$")
LOCALHOST_ALIASES = {"localhost", "127.0.0.1", "::1"}


class LicenseError(Exception):
    """Base exception for subscription license failures."""

    def __init__(self, message: str, *, code: str = "LICENSE_INVALID") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class LicenseFormatError(LicenseError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="LICENSE_FORMAT_INVALID")


class LicenseSignatureError(LicenseError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="LICENSE_SIGNATURE_INVALID")


class LicenseHostBindingError(LicenseError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="LICENSE_HOST_MISMATCH")


class LicenseExpiredError(LicenseError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="SUBSCRIPTION_RENEWAL_REQUIRED")


class LicenseClaims(BaseModel):
    """Validated claims embedded inside a Medhavat Technologies Ed25519 license key."""

    iss: str = Field(default="Medhavat Technologies")
    license_code: str = Field(description="Human-readable MLK-XXXX-XXXX-XXXX code")
    client_id: str = Field(min_length=1, max_length=100)
    client_name: str = Field(min_length=1, max_length=150)
    max_users: int = Field(ge=1, le=1_000_000)
    issued_at: datetime
    expires_at: datetime
    allowed_domain_or_localhost: str = Field(min_length=1, max_length=255)
    features: List[str] = Field(default_factory=list)

    @field_validator("license_code")
    @classmethod
    def _validate_code(cls, value: str) -> str:
        if not MLK_SHORT_CODE_PATTERN.match(value):
            raise ValueError(
                "license_code must match MLK-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}"
            )
        return value

    @field_validator("issued_at", "expires_at", mode="before")
    @classmethod
    def _parse_utc_datetime(cls, value: Any) -> datetime:
        if isinstance(value, datetime):
            dt = value
        elif isinstance(value, (int, float)):
            dt = datetime.fromtimestamp(value, tz=timezone.utc)
        elif isinstance(value, str):
            normalized = value.strip().replace("Z", "+00:00")
            dt = datetime.fromisoformat(normalized)
        else:
            raise ValueError("Invalid timestamp format in license claims.")

        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    @property
    def expires_at_naive_utc(self) -> datetime:
        return self.expires_at.astimezone(timezone.utc).replace(tzinfo=None)


@dataclass(frozen=True)
class VerifiedLicense:
    """Result of cryptographically verifying a license key."""

    raw_key: str
    claims: LicenseClaims
    status: str  # ACTIVE | GRACE | EXPIRED


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode((segment + padding).encode("ascii"))


def derive_mlk_code(client_id: str, issued_at: datetime) -> str:
    """Deterministically derive an MLK-XXXX-XXXX-XXXX identifier from client_id and issued_at."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    digest = hashlib.sha256(
        f"{client_id}:{issued_at.isoformat()}".encode("utf-8")
    ).digest()
    chars = [alphabet[b % len(alphabet)] for b in digest[:12]]
    return f"MLK-{''.join(chars[0:4])}-{''.join(chars[4:8])}-{''.join(chars[8:12])}"


def generate_ed25519_keypair() -> Tuple[str, str]:
    """Generate a fresh Ed25519 (private_pem, public_pem) pair for Medhavat Technologies."""
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key()

    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")

    public_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")

    return private_pem, public_pem


def load_ed25519_private_key(private_key_pem: str) -> Ed25519PrivateKey:
    pem = private_key_pem.strip().replace("\\n", "\n").encode("utf-8")
    key = serialization.load_pem_private_key(pem, password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("Provided private key is not an Ed25519 private key.")
    return key


def load_ed25519_public_key(public_key_pem: str) -> Ed25519PublicKey:
    if not public_key_pem or not public_key_pem.strip():
        raise LicenseSignatureError(
            "MEDHAVAT_LICENSE_PUBLIC_KEY is not configured on this server."
        )
    pem = (
        public_key_pem.strip()
        .strip('"')
        .strip("'")
        .replace("\\n", "\n")
        .encode("utf-8")
    )
    try:
        key = serialization.load_pem_public_key(pem)
    except Exception as exc:
        raise LicenseSignatureError(
            f"Invalid Ed25519 public key configuration: {exc}"
        ) from exc

    if not isinstance(key, Ed25519PublicKey):
        raise LicenseSignatureError(
            "Configured public key is not an Ed25519 public key."
        )
    return key


def sign_license_key(
    *,
    private_key_pem: str,
    client_id: str,
    client_name: str,
    max_users: int,
    expires_at: datetime,
    allowed_domain_or_localhost: str = "localhost",
    features: List[str] | None = None,
    issued_at: datetime | None = None,
    license_code: str | None = None,
    prefixed: bool = False,
) -> str:
    """Sign a Timemap subscription license token with Medhavat's Ed25519 private key."""
    private_key = load_ed25519_private_key(private_key_pem)
    issued = (issued_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    expires = (
        expires_at.replace(tzinfo=timezone.utc)
        if expires_at.tzinfo is None
        else expires_at.astimezone(timezone.utc)
    )
    if expires <= issued:
        raise ValueError("expires_at must be strictly after issued_at.")

    resolved_code = license_code or derive_mlk_code(client_id, issued)
    claims = LicenseClaims(
        license_code=resolved_code,
        client_id=client_id,
        client_name=client_name,
        max_users=max_users,
        issued_at=issued,
        expires_at=expires,
        allowed_domain_or_localhost=allowed_domain_or_localhost.strip().lower(),
        features=features
        if features is not None
        else ["timesheets", "leaves", "approvals", "webhooks", "api_keys"],
    )

    header = {"alg": "EdDSA", "typ": "JWT", "kid": "medhavat-ed25519-v1"}
    payload: Dict[str, Any] = {
        "iss": claims.iss,
        "license_code": claims.license_code,
        "client_id": claims.client_id,
        "client_name": claims.client_name,
        "max_users": claims.max_users,
        "issued_at": claims.issued_at.isoformat(),
        "expires_at": claims.expires_at.isoformat(),
        "allowed_domain_or_localhost": claims.allowed_domain_or_localhost,
        "features": claims.features,
    }

    header_b64 = _b64url_encode(
        json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    payload_b64 = _b64url_encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = private_key.sign(signing_input)
    jwt_token = f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"

    if prefixed:
        return f"{claims.license_code}:{jwt_token}"
    return jwt_token


def normalize_host(host: str | None) -> str:
    """Normalize an HTTP Host header or URL hostname by stripping port and lowercasing."""
    if not host:
        return ""
    cleaned = host.strip().lower()
    if cleaned.startswith("["):
        # IPv6 literal such as [::1]:8080
        bracket_end = cleaned.find("]")
        if bracket_end != -1:
            return cleaned[1:bracket_end]
    if ":" in cleaned:
        cleaned = cleaned.split(":", 1)[0]
    return cleaned.rstrip(".")


def is_host_allowed(bound_rule: str, candidate_host: str) -> bool:
    """Check if candidate_host satisfies the license's allowed_domain_or_localhost rule."""
    rule = normalize_host(bound_rule)
    host = normalize_host(candidate_host)

    if not rule or rule == "*":
        return True
    if not host:
        return False
    if rule in LOCALHOST_ALIASES:
        return host in LOCALHOST_ALIASES
    if rule.startswith("*."):
        base_domain = rule[2:]
        return host == base_domain or host.endswith(f".{base_domain}")
    return host == rule or host.endswith(f".{rule}")


def compute_license_status(
    expires_at: datetime,
    *,
    grace_days: int = 7,
    now: datetime | None = None,
) -> str:
    """Return ACTIVE, GRACE, or EXPIRED relative to UTC now."""
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    exp_utc = (
        expires_at.replace(tzinfo=timezone.utc)
        if expires_at.tzinfo is None
        else expires_at.astimezone(timezone.utc)
    )
    if current <= exp_utc:
        return "ACTIVE"
    if grace_days > 0 and current <= exp_utc + timedelta(days=grace_days):
        return "GRACE"
    return "EXPIRED"


def _extract_jwt_from_license_input(license_key: str) -> Tuple[str | None, str]:
    """Validate license key format and return (optional_mlk_prefix, compact_jwt)."""
    cleaned = license_key.strip()
    if not cleaned:
        raise LicenseFormatError("License key must not be empty.")

    prefixed_match = MLK_PREFIXED_JWT_PATTERN.match(cleaned)
    if prefixed_match:
        return prefixed_match.group(1), prefixed_match.group(2)

    if JWT_COMPACT_PATTERN.match(cleaned):
        return None, cleaned

    if MLK_SHORT_CODE_PATTERN.match(cleaned):
        raise LicenseSignatureError(
            "Short MLK code cannot be verified offline without its signed Ed25519 token payload."
        )

    raise LicenseFormatError(
        "License key format must match MLK-XXXX-XXXX-XXXX or a signed Ed25519 JWT token."
    )


def verify_license_key(
    license_key: str,
    public_key_pem: str,
    *,
    expected_hosts: List[str] | None = None,
    grace_days: int = 7,
    now: datetime | None = None,
    reject_if_past_expiry: bool = False,
) -> VerifiedLicense:
    """Verify Ed25519 signature, claims, host binding, and expiry status."""
    prefix_code, compact_jwt = _extract_jwt_from_license_input(license_key)
    public_key = load_ed25519_public_key(public_key_pem)

    header_b64, payload_b64, sig_b64 = compact_jwt.split(".")
    try:
        header_raw = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        signature = _b64url_decode(sig_b64)
    except Exception as exc:
        raise LicenseFormatError(f"Malformed license JWT encoding: {exc}") from exc

    if header_raw.get("alg") != "EdDSA":
        raise LicenseSignatureError(
            f"Unsupported license signing algorithm '{header_raw.get('alg')}'. Expected 'EdDSA' (Ed25519)."
        )

    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    try:
        public_key.verify(signature, signing_input)
    except InvalidSignature as exc:
        raise LicenseSignatureError(
            "Ed25519 signature verification failed against Medhavat Technologies public key."
        ) from exc

    try:
        payload_raw = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        claims = LicenseClaims.model_validate(payload_raw)
    except Exception as exc:
        raise LicenseFormatError(f"Invalid license claims payload: {exc}") from exc

    if prefix_code is not None and prefix_code != claims.license_code:
        raise LicenseSignatureError(
            "License prefix code does not match signed license_code claim."
        )

    if expected_hosts:
        for candidate in expected_hosts:
            norm = normalize_host(candidate)
            if norm and not is_host_allowed(claims.allowed_domain_or_localhost, norm):
                raise LicenseHostBindingError(
                    f"License is bound to '{claims.allowed_domain_or_localhost}' and cannot run on host '{norm}'."
                )

    status = compute_license_status(claims.expires_at, grace_days=grace_days, now=now)
    if reject_if_past_expiry and status != "ACTIVE":
        raise LicenseExpiredError(
            f"License key expired at {claims.expires_at.isoformat()} and cannot activate this instance."
        )

    return VerifiedLicense(
        raw_key=license_key.strip(),
        claims=claims,
        status=status,
    )
