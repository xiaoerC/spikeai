"""SQLAlchemy 2.0 ORM 声明基类与公共字段混入。

Usage:
    from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

    class ExampleModel(UUIDPrimaryKeyMixin, TimestampMixin, Base):
        __tablename__ = "examples"
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class UUIDPrimaryKeyMixin:
    """UUIDv4 主键字段混入。"""

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="主键 UUID",
    )


class TimestampMixin:
    """UTC 创建时间与更新时间字段混入。"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
        comment="创建时间 (UTC)",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
        comment="更新时间 (UTC)",
    )


__all__ = ["Base", "TimestampMixin", "UUIDPrimaryKeyMixin"]
