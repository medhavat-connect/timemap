"""Pydantic v2 schemas for User CRUD endpoints."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import validate_email_address, validate_password_policy


class UserCreateRequest(BaseModel):
    """Payload for POST /api/v1/users."""

    model_config = ConfigDict(extra="forbid")

    employee_code: str = Field(min_length=2, max_length=30)
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=180)
    password: str = Field(min_length=10, max_length=128)
    role_id: uuid.UUID
    manager_id: uuid.UUID | None = None
    is_active: bool = True
    annual_leave_days: Decimal = Field(
        default=Decimal("0.0"), ge=Decimal("0.0"), le=Decimal("365.0")
    )
    casual_leave_days: Decimal = Field(
        default=Decimal("0.0"), ge=Decimal("0.0"), le=Decimal("365.0")
    )
    sick_leave_days: Decimal = Field(
        default=Decimal("0.0"), ge=Decimal("0.0"), le=Decimal("365.0")
    )

    @field_validator("employee_code", "full_name")
    @classmethod
    def _clean_text(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Field must be at least 2 characters.")
        return cleaned

    @field_validator("email")
    @classmethod
    def _check_email(cls, value: str) -> str:
        return validate_email_address(value)

    @field_validator("password")
    @classmethod
    def _check_password(cls, value: str) -> str:
        return validate_password_policy(value)


class UserUpdateRequest(BaseModel):
    """Payload for PATCH /api/v1/users/{user_id}."""

    model_config = ConfigDict(extra="forbid")

    employee_code: str | None = Field(default=None, min_length=2, max_length=30)
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    email: str | None = Field(default=None, min_length=5, max_length=180)
    password: str | None = Field(default=None, min_length=10, max_length=128)
    role_id: uuid.UUID | None = None
    manager_id: uuid.UUID | None = None
    is_active: bool | None = None

    @field_validator("employee_code", "full_name")
    @classmethod
    def _clean_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Field must be at least 2 characters.")
        return cleaned

    @field_validator("email")
    @classmethod
    def _check_optional_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_email_address(value)

    @field_validator("password")
    @classmethod
    def _check_optional_password(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_password_policy(value)


class UserResponse(BaseModel):
    """Serialized User record returned by User CRUD endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    employee_code: str
    full_name: str
    email: str
    role_id: uuid.UUID
    role_name: str
    manager_id: uuid.UUID | None
    is_super_admin: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime
