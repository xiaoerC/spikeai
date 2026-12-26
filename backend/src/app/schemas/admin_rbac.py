"""管理后台动态 RBAC (部门、权限树、角色、管理员账号) Pydantic v2 模型。

Usage:
    from app.schemas.admin_rbac import DepartmentNode, PermissionNode, RoleOut, AdminUserOut
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.admin_auth import AdminRoleBrief, validate_admin_password_strength

_CODE_PATTERN = re.compile(r"^[A-Za-z0-9_:-]{1,64}$")
_USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,64}$")


class DepartmentNode(BaseModel):
    """组织部门嵌套树节点。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(description="部门 ID")
    name: str = Field(description="部门名称")
    code: str = Field(description="部门唯一编码")
    parent_id: uuid.UUID | None = Field(default=None, description="上级部门 ID")
    sort_order: int = Field(default=0, description="同级排序权重")
    status: Literal["active", "disabled"] = Field(description="部门状态")
    created_at: datetime = Field(description="创建时间 (UTC)")
    updated_at: datetime = Field(description="更新时间 (UTC)")
    children: list[DepartmentNode] = Field(default_factory=list, description="下级子部门列表")


DepartmentNode.model_rebuild()


class DepartmentCreateRequest(BaseModel):
    """创建后台组织部门请求。"""

    name: str = Field(min_length=1, max_length=64, description="部门名称")
    code: str = Field(min_length=1, max_length=64, description="部门唯一编码")
    parent_id: uuid.UUID | None = Field(default=None, description="上级部门 ID")
    sort_order: int = Field(default=0, ge=-10000, le=100000, description="排序权重")
    status: Literal["active", "disabled"] = Field(default="active", description="部门状态")

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        """去除名称首尾空白。"""
        cleaned = value.strip()
        if not cleaned:
            msg = "部门名称不能为空"
            raise ValueError(msg)
        return cleaned

    @field_validator("code")
    @classmethod
    def validate_code(cls, value: str) -> str:
        """校验部门编码字符集。"""
        cleaned = value.strip()
        if not _CODE_PATTERN.match(cleaned):
            msg = "部门编码仅支持字母、数字、下划线、冒号与连字符"
            raise ValueError(msg)
        return cleaned


class DepartmentUpdateRequest(BaseModel):
    """更新后台组织部门请求。"""

    name: str | None = Field(default=None, min_length=1, max_length=64, description="部门名称")
    parent_id: uuid.UUID | None = Field(default=None, description="上级部门 ID")
    sort_order: int | None = Field(default=None, ge=-10000, le=100000, description="排序权重")
    status: Literal["active", "disabled"] | None = Field(default=None, description="部门状态")

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        """去除名称首尾空白。"""
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            msg = "部门名称不能为空"
            raise ValueError(msg)
        return cleaned


class PermissionNode(BaseModel):
    """细粒度菜单/按钮/API 权限嵌套树节点。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(description="权限 ID")
    code: str = Field(description="权限唯一编码")
    name: str = Field(description="权限展示名称")
    resource_type: Literal["menu", "button", "api"] = Field(description="权限类型")
    parent_id: uuid.UUID | None = Field(default=None, description="父级权限 ID")
    route_path: str = Field(default="", description="菜单路由路径")
    sort_order: int = Field(default=0, description="排序权重")
    status: Literal["active", "disabled"] = Field(description="权限状态")
    children: list[PermissionNode] = Field(default_factory=list, description="子权限列表")


PermissionNode.model_rebuild()


class RoleOut(BaseModel):
    """动态 RBAC 角色详情输出。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(description="角色 ID")
    code: str = Field(description="角色唯一编码")
    name: str = Field(description="角色名称")
    description: str = Field(default="", description="角色职责说明")
    is_system: bool = Field(description="是否为系统内置不可删除角色")
    status: Literal["active", "disabled"] = Field(description="角色状态")
    permission_ids: list[uuid.UUID] = Field(default_factory=list, description="绑定权限 ID 列表")
    permission_codes: list[str] = Field(default_factory=list, description="绑定权限编码列表")
    created_at: datetime = Field(description="创建时间 (UTC)")
    updated_at: datetime = Field(description="更新时间 (UTC)")


class RoleCreateRequest(BaseModel):
    """创建动态 RBAC 角色请求。"""

    code: str = Field(min_length=1, max_length=64, description="角色唯一编码")
    name: str = Field(min_length=1, max_length=64, description="角色名称")
    description: str = Field(default="", max_length=500, description="角色职责说明")
    status: Literal["active", "disabled"] = Field(default="active", description="角色状态")
    permission_ids: list[uuid.UUID] = Field(default_factory=list, description="绑定权限 ID 列表")

    @field_validator("code")
    @classmethod
    def validate_code(cls, value: str) -> str:
        """校验角色编码格式。"""
        cleaned = value.strip()
        if not _CODE_PATTERN.match(cleaned):
            msg = "角色编码仅支持字母、数字、下划线、冒号与连字符"
            raise ValueError(msg)
        return cleaned

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        """去除名称首尾空白。"""
        cleaned = value.strip()
        if not cleaned:
            msg = "角色名称不能为空"
            raise ValueError(msg)
        return cleaned


class RoleUpdateRequest(BaseModel):
    """更新动态 RBAC 角色请求。"""

    name: str | None = Field(default=None, min_length=1, max_length=64, description="角色名称")
    description: str | None = Field(default=None, max_length=500, description="角色职责说明")
    status: Literal["active", "disabled"] | None = Field(default=None, description="角色状态")
    permission_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="覆写后的权限 ID 列表 (传 None 表示不修改权限集合)",
    )

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        """去除名称首尾空白。"""
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            msg = "角色名称不能为空"
            raise ValueError(msg)
        return cleaned


class AdminUserOut(BaseModel):
    """后台管理员列表与详情输出。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(description="管理员 ID")
    username: str = Field(description="管理员登录名")
    email: str = Field(description="管理员邮箱")
    display_name: str = Field(description="管理员姓名")
    avatar_url: str = Field(default="", description="头像路径")
    department_id: uuid.UUID | None = Field(default=None, description="所属部门 ID")
    department_name: str | None = Field(default=None, description="所属部门名称")
    is_super_admin: bool = Field(description="是否为超级管理员")
    status: Literal["active", "disabled"] = Field(description="账号状态")
    token_version: int = Field(description="当前令牌版本号")
    last_login_at: datetime | None = Field(default=None, description="最近登录时间 (UTC)")
    created_at: datetime = Field(description="创建时间 (UTC)")
    updated_at: datetime = Field(description="更新时间 (UTC)")
    roles: list[AdminRoleBrief] = Field(default_factory=list, description="已分配角色列表")


class AdminUserCreateRequest(BaseModel):
    """创建后台管理员请求。"""

    username: str = Field(min_length=3, max_length=64, description="管理员登录名")
    email: EmailStr = Field(description="管理员邮箱")
    password: str = Field(
        min_length=8,
        max_length=128,
        description="初始密码 (至少 8 位含字母与数字)",
    )
    display_name: str = Field(min_length=1, max_length=64, description="管理员展示名")
    avatar_url: str = Field(default="", max_length=500, description="头像路径")
    department_id: uuid.UUID | None = Field(default=None, description="所属部门 ID")
    is_super_admin: bool = Field(default=False, description="是否超级管理员 (仅超管可授予)")
    status: Literal["active", "disabled"] = Field(default="active", description="初始状态")
    role_ids: list[uuid.UUID] = Field(default_factory=list, description="初始绑定角色 ID 列表")

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        """校验管理员登录名字符集。"""
        cleaned = value.strip()
        if not _USERNAME_PATTERN.match(cleaned):
            msg = "登录名须为 3-64 位字母、数字、下划线、点或连字符"
            raise ValueError(msg)
        return cleaned

    @field_validator("display_name")
    @classmethod
    def strip_display_name(cls, value: str) -> str:
        """去除展示名首尾空白。"""
        cleaned = value.strip()
        if not cleaned:
            msg = "管理员姓名不能为空"
            raise ValueError(msg)
        return cleaned

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        """校验初始密码复杂度。"""
        return validate_admin_password_strength(value)


class AdminUserUpdateRequest(BaseModel):
    """更新后台管理员请求。"""

    display_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=64,
        description="管理员展示名",
    )
    email: EmailStr | None = Field(default=None, description="管理员邮箱")
    avatar_url: str | None = Field(default=None, max_length=500, description="头像路径")
    department_id: uuid.UUID | None = Field(default=None, description="所属部门 ID")
    is_super_admin: bool | None = Field(default=None, description="超级管理员标记 (仅超管可变更)")
    status: Literal["active", "disabled"] | None = Field(default=None, description="账号状态")
    role_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="覆写后的角色 ID 列表 (传 None 表示不变更角色)",
    )

    @field_validator("display_name")
    @classmethod
    def strip_display_name(cls, value: str | None) -> str | None:
        """去除展示名首尾空白。"""
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            msg = "管理员姓名不能为空"
            raise ValueError(msg)
        return cleaned


class AdminResetPasswordRequest(BaseModel):
    """重置指定管理员密码请求。"""

    new_password: str = Field(
        min_length=8,
        max_length=128,
        description="新密码 (至少 8 位含字母与数字)",
    )

    @field_validator("new_password")
    @classmethod
    def check_password(cls, value: str) -> str:
        """校验重置密码复杂度。"""
        return validate_admin_password_strength(value)


class AdminActionAck(BaseModel):
    """后台管理操作确认响应。"""

    affected_id: uuid.UUID = Field(description="受影响资源 ID")
    detail: str = Field(description="操作结果摘要")


__all__ = [
    "AdminActionAck",
    "AdminResetPasswordRequest",
    "AdminUserCreateRequest",
    "AdminUserOut",
    "AdminUserUpdateRequest",
    "DepartmentCreateRequest",
    "DepartmentNode",
    "DepartmentUpdateRequest",
    "PermissionNode",
    "RoleCreateRequest",
    "RoleOut",
    "RoleUpdateRequest",
]
