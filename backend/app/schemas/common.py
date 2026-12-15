"""Standard API envelope and shared validation rules (email & password policy)."""

from __future__ import annotations

import re
from typing import Any, Dict, Generic, Optional, TypeVar

from pydantic import BaseModel, ConfigDict


T = TypeVar("T")

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,63}$")


def validate_email_address(value: str) -> str:
    """Validate email syntax (supports both public domains and on-premise intranet domains)."""
    cleaned = value.strip().lower()
    if not EMAIL_REGEX.match(cleaned):
        raise ValueError("Invalid email address format.")
    return cleaned


def validate_password_policy(value: str) -> str:
    """Enforce Timemap password policy from AUTHENTICATION_AND_SECURITY.md:
    Minimum 10 characters, at least 1 uppercase, 1 lowercase, 1 number, and 1 special character.
    """
    if len(value) < 10:
        raise ValueError("Password must be at least 10 characters long.")
    if len(value) > 128:
        raise ValueError("Password must not exceed 128 characters.")
    if not re.search(r"[A-Z]", value):
        raise ValueError("Password must contain at least one uppercase letter.")
    if not re.search(r"[a-z]", value):
        raise ValueError("Password must contain at least one lowercase letter.")
    if not re.search(r"[0-9]", value):
        raise ValueError("Password must contain at least one number.")
    if not re.search(r"[^A-Za-z0-9]", value):
        raise ValueError("Password must contain at least one special character.")
    return value


class PaginationMeta(BaseModel):
    """Pagination metadata inside the standard API envelope."""

    page: int
    per_page: int
    total: int


class ApiResponse(BaseModel, Generic[T]):
    """Standard Timemap `/api/v1` JSON response envelope."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    success: bool = True
    data: T
    meta: Optional[Dict[str, Any]] = None
    error: Optional[Dict[str, Any]] = None
