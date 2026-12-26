"""SQLAlchemy 2.0 ORM 数据模型聚合包。

导入全部实体模型确保 ``Base.metadata`` 完整注册, 供 Alembic 单轨迁移与业务层复用。
"""

from __future__ import annotations

from app.models.admin import (
    AdminDepartment,
    AdminPermission,
    AdminRole,
    AdminUser,
    AuditLog,
    admin_role_permissions,
    admin_user_roles,
)
from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.user import (
    DailyCheckin,
    RefreshToken,
    User,
    UserProfile,
    UserWallet,
    WalletTransaction,
)

__all__ = [
    "AdminDepartment",
    "AdminPermission",
    "AdminRole",
    "AdminUser",
    "AuditLog",
    "Base",
    "DailyCheckin",
    "RefreshToken",
    "TimestampMixin",
    "UUIDPrimaryKeyMixin",
    "User",
    "UserProfile",
    "UserWallet",
    "WalletTransaction",
    "admin_role_permissions",
    "admin_user_roles",
]
