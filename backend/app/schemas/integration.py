"""Pydantic v2 schemas for Scoped External API Keys, HRIS/ERP Sync, Webhooks, and License Management."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
import re
from typing import List, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import validate_email_address


VALID_API_KEY_SCOPES = (
    "timesheets:read",
    "users:sync",
    "projects:sync",
)

SUPPORTED_WEBHOOK_EVENTS = (
    "timesheet.submitted",
    "timesheet.approved",
    "timesheet.adjustment_requested",
    "leave.approved",
    "user.created",
)

PROJECT_CODE_PATTERN = re.compile(r"^[A-Z0-9_-]{2,20}$")


class ApiKeyCreateRequest(BaseModel):
    """Payload for POST /api/v1/integrations/api-keys."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=100)
    scopes: List[str] = Field(min_length=1)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("API key name must be at least 2 characters.")
        return cleaned

    @field_validator("scopes")
    @classmethod
    def _validate_scopes(cls, values: List[str]) -> List[str]:
        normalized: List[str] = []
        for raw in values:
            scope = raw.strip()
            if scope not in VALID_API_KEY_SCOPES:
                raise ValueError(
                    f"Unsupported API key scope '{scope}'. "
                    f"Allowed scopes: {', '.join(VALID_API_KEY_SCOPES)}."
                )
            if scope not in normalized:
                normalized.append(scope)
        if not normalized:
            raise ValueError("At least one valid scope is required.")
        return normalized


class ApiKeyResponse(BaseModel):
    """Public metadata of a stored API key (never exposes raw key or SHA-256 hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    key_prefix: str
    scopes: List[str]
    is_active: bool
    last_used_at: datetime | None = None


class ApiKeyCreatedResponse(ApiKeyResponse):
    """Returned ONCE upon POST /api/v1/integrations/api-keys creation."""

    raw_key: str


class ExportedTimesheetEntryItem(BaseModel):
    """Project-date hour cell inside an exported payroll timesheet."""

    project_code: str
    project_name: str
    is_billable: bool
    work_date: date
    hours: Decimal
    task_note: str | None = None


class ExportedTimesheetItem(BaseModel):
    """Payroll/ERP export representation of a timesheet."""

    id: uuid.UUID
    employee_code: str
    employee_name: str
    employee_email: str
    period_code: str
    week_start_date: date
    week_end_date: date
    total_hours: Decimal
    status: str
    submitted_at: datetime | None = None
    approved_at: datetime | None = None
    entries: List[ExportedTimesheetEntryItem]


class HrisUserSyncItem(BaseModel):
    """Single employee record pushed from an external HRIS."""

    model_config = ConfigDict(extra="forbid")

    employee_code: str = Field(min_length=2, max_length=30)
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=180)
    is_active: bool = True
    role_name: str = Field(default="Employee", min_length=2, max_length=50)
    manager_employee_code: str | None = Field(default=None, max_length=30)

    @field_validator("employee_code", "full_name")
    @classmethod
    def _clean_str(cls, value: str) -> str:
        return " ".join(value.strip().split())

    @field_validator("email")
    @classmethod
    def _check_email(cls, value: str) -> str:
        return validate_email_address(value)


class HrisUsersSyncRequest(BaseModel):
    """Batch HRIS employee sync payload for POST /api/v1/integrations/sync/users."""

    model_config = ConfigDict(extra="forbid")

    users: List[HrisUserSyncItem] = Field(min_length=1, max_length=500)


class HrisUsersSyncResult(BaseModel):
    """Summary returned by HRIS user synchronization."""

    created: int
    updated: int
    deactivated: int
    active_users: int
    max_users: int


class ErpProjectSyncItem(BaseModel):
    """Single project record pushed from an external ERP."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=120)
    client_name: str | None = Field(default=None, max_length=120)
    is_billable: bool = True
    status: Literal["ACTIVE", "ARCHIVED"] = "ACTIVE"
    assigned_employee_codes: List[str] | None = None

    @field_validator("code")
    @classmethod
    def _normalize_code(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not PROJECT_CODE_PATTERN.fullmatch(cleaned):
            raise ValueError(
                "Project code must be 2..20 chars of A-Z, 0-9, underscore, or hyphen."
            )
        return cleaned

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        return " ".join(value.strip().split())


class ErpProjectsSyncRequest(BaseModel):
    """Batch ERP project sync payload for POST /api/v1/integrations/sync/projects."""

    model_config = ConfigDict(extra="forbid")

    projects: List[ErpProjectSyncItem] = Field(min_length=1, max_length=500)


class ErpProjectsSyncResult(BaseModel):
    """Summary returned by ERP project synchronization."""

    created: int
    updated: int
    total_synced: int


class WebhookCreateRequest(BaseModel):
    """Payload for POST /api/v1/integrations/webhooks."""

    model_config = ConfigDict(extra="forbid")

    event_type: str = Field(min_length=3, max_length=60)
    target_url: str = Field(min_length=10, max_length=500)
    secret: str | None = Field(default=None, min_length=16, max_length=128)

    @field_validator("event_type")
    @classmethod
    def _validate_event_type(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned not in SUPPORTED_WEBHOOK_EVENTS:
            raise ValueError(
                f"Unsupported webhook event_type '{cleaned}'. "
                f"Supported events: {', '.join(SUPPORTED_WEBHOOK_EVENTS)}."
            )
        return cleaned

    @field_validator("target_url")
    @classmethod
    def _validate_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
            raise ValueError("target_url must start with https:// or http://.")
        return cleaned


class WebhookResponse(BaseModel):
    """Serialized webhook subscription (omits secret)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_type: str
    target_url: str
    is_active: bool


class WebhookCreatedResponse(WebhookResponse):
    """Returned ONCE on webhook creation so client can verify X-Timemap-Signature."""

    secret: str


class LicenseDetailResponse(BaseModel):
    """Active Medhavat subscription license details for GET /api/v1/license."""

    client_id: str
    license_code: str
    client_name: str
    max_users: int
    active_users: int
    bound_host: str | None
    issued_at: datetime
    expires_at: datetime
    features: List[str]
    status: str
    activated_at: datetime


class LicenseActivateRequest(BaseModel):
    """Payload for POST /api/v1/license/activate."""

    model_config = ConfigDict(extra="forbid")

    license_key: str = Field(min_length=10, max_length=8192)
