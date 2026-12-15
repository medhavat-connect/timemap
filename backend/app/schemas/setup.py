"""Pydantic v2 strict validation schemas for first-run system setup."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import re
from typing import Any, Dict, List, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,63}$")


CycleType = Literal["WEEKLY", "FORTNIGHT"]
WeekdayName = Literal[
    "MONDAY",
    "TUESDAY",
    "WEDNESDAY",
    "THURSDAY",
    "FRIDAY",
    "SATURDAY",
    "SUNDAY",
]


class SetupLicenseSummary(BaseModel):
    """Non-sensitive summary of the active subscription license."""

    model_config = ConfigDict(from_attributes=True)

    client_name: str
    max_users: int
    active_users: int
    bound_host: str | None
    expires_at: datetime
    status: str


class SetupStatusResponse(BaseModel):
    """Response payload for GET /api/v1/setup/status."""

    is_initialized: bool
    app_name: str
    configured_host: str
    company_name: str | None = None
    cycle_type: str | None = None
    license: SetupLicenseSummary | None = None


class SuperAdminCreateInput(BaseModel):
    """Initial Super Admin account details."""

    model_config = ConfigDict(extra="forbid")

    employee_code: str = Field(default="EMP-0001", min_length=2, max_length=30)
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=180)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_PATTERN.match(cleaned):
            raise ValueError("Invalid email address format.")
        return cleaned

    @field_validator("employee_code", "full_name")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("password")
    @classmethod
    def _validate_password_strength(cls, value: str) -> str:
        if not re.search(r"[A-Z]", value):
            raise ValueError("Password must contain at least one uppercase letter.")
        if not re.search(r"[a-z]", value):
            raise ValueError("Password must contain at least one lowercase letter.")
        if not re.search(r"[0-9]", value):
            raise ValueError("Password must contain at least one digit.")
        return value


class SystemSettingsInput(BaseModel):
    """Initial organization timesheet & policy configuration."""

    model_config = ConfigDict(extra="forbid")

    company_name: str | None = Field(default=None, min_length=2, max_length=150)
    cycle_type: CycleType = "FORTNIGHT"
    daily_max_hours: Decimal = Field(
        default=Decimal("8.00"), gt=Decimal("0.00"), le=Decimal("24.00")
    )
    weekly_target_hours: Decimal = Field(
        default=Decimal("40.00"), gt=Decimal("0.00"), le=Decimal("168.00")
    )
    overtime_allowed: bool = True
    max_daily_hard_cap: Decimal = Field(
        default=Decimal("16.00"), gt=Decimal("0.00"), le=Decimal("24.00")
    )
    submission_deadline_day: WeekdayName = "FRIDAY"

    @model_validator(mode="after")
    def _check_caps(self) -> "SystemSettingsInput":
        if self.max_daily_hard_cap < self.daily_max_hours:
            raise ValueError(
                "max_daily_hard_cap must be greater than or equal to daily_max_hours."
            )
        return self


class SetupInitializeRequest(BaseModel):
    """Request payload for POST /api/v1/setup/initialize.

    Accepts canonical nested `super_admin` and `settings` objects as well as
    convenience flat `admin_*` / settings keys for ergonomic client integration.
    """

    model_config = ConfigDict(extra="forbid")

    license_key: str = Field(min_length=10, max_length=8192)
    super_admin: SuperAdminCreateInput
    client_admin: SuperAdminCreateInput | None = None
    settings: SystemSettingsInput = Field(default_factory=SystemSettingsInput)

    @model_validator(mode="before")
    @classmethod
    def _normalize_flat_payload(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data

        normalized: Dict[str, Any] = dict(data)

        # Support flat admin_* keys if super_admin object was not explicitly nested
        if "super_admin" not in normalized and any(
            k in normalized
            for k in (
                "admin_email",
                "admin_password",
                "admin_full_name",
                "admin_employee_code",
            )
        ):
            super_admin_dict: Dict[str, Any] = {}
            if "admin_employee_code" in normalized:
                super_admin_dict["employee_code"] = normalized.pop("admin_employee_code")
            if "admin_full_name" in normalized:
                super_admin_dict["full_name"] = normalized.pop("admin_full_name")
            if "admin_email" in normalized:
                super_admin_dict["email"] = normalized.pop("admin_email")
            if "admin_password" in normalized:
                super_admin_dict["password"] = normalized.pop("admin_password")
            normalized["super_admin"] = super_admin_dict

        # Support top-level settings fields if `settings` object was not nested
        setting_fields = {
            "company_name",
            "cycle_type",
            "daily_max_hours",
            "weekly_target_hours",
            "overtime_allowed",
            "max_daily_hard_cap",
            "submission_deadline_day",
        }
        present_setting_keys = setting_fields.intersection(normalized.keys())
        if present_setting_keys:
            existing_settings = dict(normalized.get("settings") or {})
            for key in present_setting_keys:
                existing_settings.setdefault(key, normalized.pop(key))
            normalized["settings"] = existing_settings

        return normalized


class SetupInitializeResponse(BaseModel):
    """Response payload for POST /api/v1/setup/initialize."""

    initialized: bool = True
    company_name: str
    cycle_type: str
    super_admin_id: uuid.UUID
    super_admin_email: str
    client_admin_id: uuid.UUID | None = None
    client_admin_email: str | None = None
    seeded_roles: List[str]
    license: SetupLicenseSummary
