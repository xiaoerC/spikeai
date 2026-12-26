"""ORM 数据模型包导出。

所有业务模型模块均须在此导入并挂载至 ``Base.metadata``, 以便 Alembic 自动发现架构变更。
"""

from __future__ import annotations

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

__all__ = ["Base", "TimestampMixin", "UUIDPrimaryKeyMixin"]
