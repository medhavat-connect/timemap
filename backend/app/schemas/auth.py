"""Pydantic v2 schemas for Authentication endpoints."""

from __future__ import annotations

from typing import List
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import validate_email_address


class LoginRequest(BaseModel):
    """Credentials payload for POST /api/v1/auth/login."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=5, max_length=180)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        return validate_email_address(value)


class AuthenticatedUserProfile(BaseModel):
    """Public profile returned on login, refresh, and /auth/me."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    employee_code: str
    full_name: str
    email: str
    role_id: uuid.UUID
    role_name: str
    manager_id: uuid.UUID | None = None
    is_super_admin: bool
    is_active: bool
    permissions: List[str]


class AuthTokenData(BaseModel):
    """Access token and user context returned inside ApiResponse.data."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: AuthenticatedUserProfile
    permissions: List[str]


class LogoutData(BaseModel):
    """Logout confirmation payload."""

    logged_out: bool = True
