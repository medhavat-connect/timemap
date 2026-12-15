"""SQLAlchemy 2.0 Declarative Base and cross-database column helpers."""

from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import DateTime, MetaData, Uuid
from sqlalchemy.orm import DeclarativeBase


NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

# Portable CHAR(36) UUID across MySQL 8.0+ and PostgreSQL 15+
UUID_CHAR36 = Uuid(as_uuid=True, native_uuid=False)

# UTC naive DateTime column stored uniformly in UTC across MySQL DATETIME and PostgreSQL TIMESTAMP
UTC_DATETIME = DateTime(timezone=False)


def utcnow_naive() -> datetime:
    """Return current UTC timestamp without tzinfo for portable DATETIME storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    """Declarative base for all Timemap ORM models."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
