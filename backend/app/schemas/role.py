"""Pydantic v2 schemas for Dynamic RBAC Roles and Permission Catalog."""

from __future__ import annotations

from typing import List
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator


ALL_ASSIGNABLE_PERMISSIONS: List[str] = [
    "dashboard:read",
    "license:read",
    "license:manage",
    "settings:read",
    "settings:manage",
    "roles:read",
    "roles:manage",
    "users:read",
    "users:manage",
    "projects:read",
    "projects:manage",
    "timesheet:read",
    "timesheet:create",
    "timesheet:approve",
    "leave:read",
    "leave:create",
    "leave:approve",
    "holidays:read",
    "holidays:manage",
    "integrations:read",
    "integrations:manage",
    "audit:read",
]

VALID_PERMISSION_SET = set(ALL_ASSIGNABLE_PERMISSIONS)


def _normalize_and_validate_permissions(values: List[str]) -> List[str]:
    seen: List[str] = []
    for raw in values:
        perm = raw.strip()
        if not perm:
            continue
        if perm not in VALID_PERMISSION_SET:
            raise ValueError(
                f"Unknown or restricted permission '{perm}'. "
                f"Allowed permissions: {', '.join(ALL_ASSIGNABLE_PERMISSIONS)}."
            )
        if perm not in seen:
            seen.append(perm)
    return seen


class RoleCreateRequest(BaseModel):
    """Payload for POST /api/v1/roles."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=50)
    description: str | None = Field(default=None, max_length=255)
    permissions: List[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Role name must be at least 2 characters.")
        return cleaned

    @field_validator("permissions")
    @classmethod
    def _check_permissions(cls, values: List[str]) -> List[str]:
        return _normalize_and_validate_permissions(values)


class RoleUpdateRequest(BaseModel):
    """Payload for PATCH /api/v1/roles/{role_id}."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=50)
    description: str | None = Field(default=None, max_length=255)
    permissions: List[str] | None = None

    @field_validator("name")
    @classmethod
    def _clean_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Role name must be at least 2 characters.")
        return cleaned

    @field_validator("permissions")
    @classmethod
    def _check_optional_permissions(cls, values: List[str] | None) -> List[str] | None:
        if values is None:
            return None
        return _normalize_and_validate_permissions(values)


class RoleResponse(BaseModel):
    """Serialized RBAC Role representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    permissions: List[str]
    is_system_role: bool


class PermissionCatalogResponse(BaseModel):
    """Catalog of assignable RBAC permission strings."""

    permissions: List[str]
