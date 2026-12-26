"""后台组织架构、管理员账号、动态 RBAC 与不可篡改审计日志模型。

Usage:
    from app.models.admin import (
        AdminDepartment,
        AdminPermission,
        AdminRole,
        AdminUser,
        AuditLog,
    )
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

admin_user_roles = Table(
    "admin_user_roles",
    Base.metadata,
    Column(
        "admin_user_id",
        Uuid(as_uuid=True),
        ForeignKey("admin_users.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "admin_role_id",
        Uuid(as_uuid=True),
        ForeignKey("admin_roles.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)

admin_role_permissions = Table(
    "admin_role_permissions",
    Base.metadata,
    Column(
        "admin_role_id",
        Uuid(as_uuid=True),
        ForeignKey("admin_roles.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "admin_permission_id",
        Uuid(as_uuid=True),
        ForeignKey("admin_permissions.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class AdminDepartment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """后台组织部门表 (支持多级树形结构)。"""

    __tablename__ = "admin_departments"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'disabled')", name="admin_dept_status_valid"),
    )

    name: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="部门名称",
    )
    code: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
        index=True,
        comment="部门唯一编码",
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("admin_departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="上级部门 ID",
    )
    sort_order: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
        comment="同级排序权重",
    )
    status: Mapped[str] = mapped_column(
        String(16),
        default="active",
        server_default="active",
        nullable=False,
        comment="部门状态 (active / disabled)",
    )


class AdminPermission(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """后台细粒度菜单与操作权限表。"""

    __tablename__ = "admin_permissions"
    __table_args__ = (
        CheckConstraint(
            "resource_type IN ('menu', 'button', 'api')",
            name="admin_perm_resource_type_valid",
        ),
        CheckConstraint("status IN ('active', 'disabled')", name="admin_perm_status_valid"),
    )

    code: Mapped[str] = mapped_column(
        String(128),
        unique=True,
        nullable=False,
        index=True,
        comment="权限唯一编码 (如 admin:finance:refund)",
    )
    name: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="权限展示名称",
    )
    resource_type: Mapped[str] = mapped_column(
        String(16),
        default="api",
        server_default="api",
        nullable=False,
        comment="权限类型 (menu / button / api)",
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("admin_permissions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="父级权限 ID",
    )
    route_path: Mapped[str] = mapped_column(
        String(128),
        default="",
        server_default="",
        nullable=False,
        comment="前端菜单路由路径 (仅 menu 类型使用)",
    )
    sort_order: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
        comment="排序权重",
    )
    status: Mapped[str] = mapped_column(
        String(16),
        default="active",
        server_default="active",
        nullable=False,
        comment="权限状态 (active / disabled)",
    )


class AdminRole(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """后台动态 RBAC 角色表。"""

    __tablename__ = "admin_roles"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'disabled')", name="admin_role_status_valid"),
    )

    code: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
        index=True,
        comment="角色唯一编码 (如 super_admin / ops_auditor)",
    )
    name: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="角色名称",
    )
    description: Mapped[str] = mapped_column(
        Text,
        default="",
        server_default="",
        nullable=False,
        comment="角色职责说明",
    )
    is_system: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False,
        comment="是否为系统内置不可删除角色",
    )
    status: Mapped[str] = mapped_column(
        String(16),
        default="active",
        server_default="active",
        nullable=False,
        comment="角色状态 (active / disabled)",
    )

    permissions: Mapped[list[AdminPermission]] = relationship(
        "AdminPermission",
        secondary=admin_role_permissions,
        lazy="selectin",
    )


class AdminUser(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """后台管理员账号表 (与 C 端 users 物理隔离)。"""

    __tablename__ = "admin_users"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'disabled')", name="admin_user_status_valid"),
        CheckConstraint("token_version >= 1", name="admin_user_token_version_positive"),
    )

    username: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
        index=True,
        comment="管理员登录名",
    )
    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
        comment="管理员邮箱",
    )
    hashed_password: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="Bcrypt 哈希密码",
    )
    display_name: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="管理员姓名/展示名",
    )
    avatar_url: Mapped[str] = mapped_column(
        Text,
        default="",
        server_default="",
        nullable=False,
        comment="管理员头像路径",
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("admin_departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="所属部门 ID",
    )
    is_super_admin: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False,
        comment="是否超级管理员",
    )
    status: Mapped[str] = mapped_column(
        String(16),
        default="active",
        server_default="active",
        nullable=False,
        index=True,
        comment="账号状态 (active / disabled)",
    )
    token_version: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default="1",
        nullable=False,
        comment="令牌版本号, 改密/禁用/权限收缩时递增",
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="最近登录时间 (UTC)",
    )

    department: Mapped[AdminDepartment | None] = relationship("AdminDepartment", lazy="selectin")
    roles: Mapped[list[AdminRole]] = relationship(
        "AdminRole",
        secondary=admin_user_roles,
        lazy="selectin",
    )


class AuditLog(UUIDPrimaryKeyMixin, Base):
    """全站不可篡改审计日志表 (运行时账号仅具 SELECT/INSERT 权限)。"""

    __tablename__ = "audit_logs"
    __table_args__ = (
        CheckConstraint(
            "actor_type IN ('client', 'admin', 'system')",
            name="audit_logs_actor_type_valid",
        ),
        CheckConstraint(
            "status IN ('success', 'denied', 'failed')",
            name="audit_logs_status_valid",
        ),
        Index("ix_audit_logs_actor_created", "actor_type", "actor_id", "created_at"),
        Index("ix_audit_logs_action_created", "action", "created_at"),
        Index("ix_audit_logs_resource", "resource_type", "resource_id"),
    )

    actor_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        comment="操作主体类型 (client / admin / system)",
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
        index=True,
        comment="操作主体 UUID",
    )
    actor_name: Mapped[str] = mapped_column(
        String(128),
        default="",
        server_default="",
        nullable=False,
        comment="操作主体冗余名称快照",
    )
    action: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        comment="审计动作编码 (如 admin:finance:refund / auth:login)",
    )
    resource_type: Mapped[str] = mapped_column(
        String(64),
        default="",
        server_default="",
        nullable=False,
        comment="目标资源类型",
    )
    resource_id: Mapped[str] = mapped_column(
        String(64),
        default="",
        server_default="",
        nullable=False,
        comment="目标资源标识",
    )
    request_id: Mapped[str] = mapped_column(
        String(64),
        default="",
        server_default="",
        nullable=False,
        index=True,
        comment="请求全链路追踪 ID (X-Request-ID)",
    )
    ip_address: Mapped[str] = mapped_column(
        String(64),
        default="",
        server_default="",
        nullable=False,
        comment="来源 IP 地址",
    )
    user_agent: Mapped[str] = mapped_column(
        String(255),
        default="",
        server_default="",
        nullable=False,
        comment="客户端 User-Agent",
    )
    status: Mapped[str] = mapped_column(
        String(16),
        default="success",
        server_default="success",
        nullable=False,
        comment="执行结果状态 (success / denied / failed)",
    )
    detail_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=dict,
        server_default=text("'{}'::jsonb"),
        nullable=False,
        comment="脱敏后的结构化审计详情",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
        index=True,
        comment="事件记录时间 (UTC)",
    )


__all__ = [
    "AdminDepartment",
    "AdminPermission",
    "AdminRole",
    "AdminUser",
    "AuditLog",
    "admin_role_permissions",
    "admin_user_roles",
]
