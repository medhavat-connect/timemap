"""Pydantic schemas for project catalog and user-project assignments."""

from __future__ import annotations

import re
import uuid
from typing import List, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


ProjectStatus = Literal["ACTIVE", "ARCHIVED"]

PROJECT_CODE_REGEX = re.compile(r"^[A-Z0-9_-]+$")


def _normalize_project_code(value: str | None) -> str | None:
    """Strip and uppercase project codes, validating the allowed character set."""
    if value is None:
        return None
    cleaned = value.strip().upper()
    if not PROJECT_CODE_REGEX.fullmatch(cleaned):
        raise ValueError(
            "Project code may contain only uppercase letters, digits, underscores, and hyphens."
        )
    return cleaned


def _strip_required_text(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip()


def _strip_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


class ProjectCreateRequest(BaseModel):
    """Request payload for creating a billable or internal project."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=120)
    client_name: str | None = Field(default=None, max_length=120)
    is_billable: bool = True
    status: ProjectStatus = "ACTIVE"

    @field_validator("code", mode="before")
    @classmethod
    def _clean_code(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("code")
    @classmethod
    def _validate_code(cls, value: str) -> str:
        cleaned = _normalize_project_code(value)
        assert cleaned is not None
        return cleaned

    @field_validator("name", mode="before")
    @classmethod
    def _clean_name(cls, value: object) -> object:
        if isinstance(value, str):
            return _strip_required_text(value)
        return value

    @field_validator("client_name", mode="before")
    @classmethod
    def _clean_client_name(cls, value: object) -> object:
        if isinstance(value, str):
            return _strip_optional_text(value)
        return value


class ProjectUpdateRequest(BaseModel):
    """Partial update payload for an existing project."""

    model_config = ConfigDict(extra="forbid")

    code: str | None = Field(default=None, min_length=2, max_length=20)
    name: str | None = Field(default=None, min_length=2, max_length=120)
    client_name: str | None = Field(default=None, max_length=120)
    is_billable: bool | None = None
    status: ProjectStatus | None = None

    @field_validator("code", mode="before")
    @classmethod
    def _clean_code(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("code")
    @classmethod
    def _validate_code(cls, value: str | None) -> str | None:
        return _normalize_project_code(value)

    @field_validator("name", mode="before")
    @classmethod
    def _clean_name(cls, value: object) -> object:
        if isinstance(value, str):
            return _strip_required_text(value)
        return value

    @field_validator("client_name", mode="before")
    @classmethod
    def _clean_client_name(cls, value: object) -> object:
        if isinstance(value, str):
            return _strip_optional_text(value)
        return value


class ProjectAssignmentRequest(BaseModel):
    """Payload for assigning users to a project."""

    model_config = ConfigDict(extra="forbid")

    user_ids: List[uuid.UUID] = Field(min_length=1)


class ProjectResponse(BaseModel):
    """Project representation returned by project endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    client_name: str | None
    is_billable: bool
    status: str


class ProjectAssignmentResponse(BaseModel):
    """Response payload listing all user IDs assigned to a project."""

    model_config = ConfigDict(from_attributes=True)

    project_id: uuid.UUID
    assigned_user_ids: List[uuid.UUID]
