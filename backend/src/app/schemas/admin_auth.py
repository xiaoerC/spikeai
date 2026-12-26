"""管理后台认证、动态菜单树与管理员会话强类型 Pydantic v2 模型。

Usage:
    from app.schemas.admin_auth import AdminLoginRequest, AdminLoginResponse, AdminMeResponse
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def validate_admin_password_strength(value: str) -> str:
    """校验后台密码强度: 至少 8 位且同时包含字母与数字。"""
    if len(value) < 8:
        msg = "密码长度不能少于 8 位"
        raise ValueError(msg)
    has_letter = any(ch.isalpha() for ch in value)
    has_digit = any(ch.isdigit() for ch in value)
    if not (has_letter and has_digit):
        msg = "密码必须同时包含字母与数字"
        raise ValueError(msg)
    return value


class AdminDepartmentBrief(BaseModel):
    """管理员所属部门简要信息。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(description="部门 ID")
    code: str = Field(description="部门唯一编码")
    name: str = Field(description="部门名称")


class AdminRoleBrief(BaseModel):
    """管理员关联角色简要信息。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(description="角色 ID")
    code: str = Field(description="角色唯一编码")
    name: str = Field(description="角色名称")
    is_system: bool = Field(description="是否为系统内置角色")
    status: Literal["active", "disabled"] = Field(description="角色状态")


class AdminMenuNode(BaseModel):
    """后台动态嵌套菜单树节点。"""

    id: uuid.UUID = Field(description="菜单权限 ID")
    code: str = Field(description="菜单权限编码")
    name: str = Field(description="菜单展示名称")
    route_path: str = Field(default="", description="前端路由路径")
    sort_order: int = Field(default=0, description="同级排序权重")
    children: list[AdminMenuNode] = Field(default_factory=list, description="子菜单列表")


AdminMenuNode.model_rebuild()


class AdminProfileOut(BaseModel):
    """管理员当前资料载荷。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(description="管理员 ID")
    username: str = Field(description="管理员登录名")
    email: str = Field(description="管理员邮箱")
    display_name: str = Field(description="管理员姓名")
    avatar_url: str = Field(default="", description="头像路径")
    department_id: uuid.UUID | None = Field(default=None, description="所属部门 ID")
    department: AdminDepartmentBrief | None = Field(default=None, description="所属部门简要信息")
    is_super_admin: bool = Field(description="是否为超级管理员")
    status: Literal["active", "disabled"] = Field(description="账号状态")
    last_login_at: datetime | None = Field(default=None, description="最近登录时间 (UTC)")
    created_at: datetime = Field(description="创建时间 (UTC)")
    roles: list[AdminRoleBrief] = Field(default_factory=list, description="已绑定角色列表")


class AdminTokenPair(BaseModel):
    """后台双令牌签发响应。"""

    access_token: str = Field(description="后台 Access Token (aud=spikeai:admin)")
    refresh_token: str = Field(description="后台 Refresh Token 原文")
    token_type: Literal["bearer"] = Field(default="bearer", description="令牌类型")
    expires_in: int = Field(ge=1, description="Access Token 有效秒数")
    access_token_expires_at: datetime = Field(description="Access Token 过期时间 (UTC)")
    refresh_token_expires_at: datetime = Field(description="Refresh Token 过期时间 (UTC)")


class AdminLoginRequest(BaseModel):
    """后台管理员登录请求 (支持用户名或邮箱)。"""

    account: str = Field(
        min_length=1,
        max_length=255,
        description="管理员用户名或邮箱",
    )
    password: str = Field(
        min_length=1,
        max_length=128,
        description="管理员登录密码",
    )

    @field_validator("account")
    @classmethod
    def normalize_account(cls, value: str) -> str:
        """去除账号首尾空白并禁止空字符串。"""
        cleaned = value.strip()
        if not cleaned:
            msg = "登录账号不能为空"
            raise ValueError(msg)
        return cleaned


class AdminLoginResponse(AdminTokenPair):
    """后台登录成功响应 (含令牌对、管理员资料、权限集合与动态菜单树)。"""

    admin: AdminProfileOut = Field(description="管理员资料")
    permissions: list[str] = Field(default_factory=list, description="激活权限码集合")
    menus: list[AdminMenuNode] = Field(default_factory=list, description="动态嵌套菜单树")


class AdminRefreshRequest(BaseModel):
    """后台 Refresh Token 轮换请求。"""

    refresh_token: str = Field(
        min_length=16,
        max_length=512,
        description="当前持有的后台 Refresh Token",
    )


class AdminLogoutRequest(BaseModel):
    """后台登出请求 (可选附带 Refresh Token 一并吊销)。"""

    refresh_token: str | None = Field(
        default=None,
        max_length=512,
        description="可选的后台 Refresh Token",
    )


class AdminChangePasswordRequest(BaseModel):
    """管理员自主修改密码请求。"""

    old_password: str = Field(min_length=1, max_length=128, description="当前旧密码")
    new_password: str = Field(
        min_length=8,
        max_length=128,
        description="新密码 (至少 8 位且包含字母与数字)",
    )

    @field_validator("new_password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        """校验新密码复杂度。"""
        return validate_admin_password_strength(value)


class AdminMeResponse(BaseModel):
    """当前管理员会话详情 (资料、角色、权限码与动态菜单树)。"""

    profile: AdminProfileOut = Field(description="管理员资料")
    roles: list[AdminRoleBrief] = Field(default_factory=list, description="绑定角色列表")
    permissions: list[str] = Field(default_factory=list, description="激活权限码列表")
    menus: list[AdminMenuNode] = Field(default_factory=list, description="动态构建的嵌套菜单树")


__all__ = [
    "AdminChangePasswordRequest",
    "AdminDepartmentBrief",
    "AdminLoginRequest",
    "AdminLoginResponse",
    "AdminLogoutRequest",
    "AdminMeResponse",
    "AdminMenuNode",
    "AdminProfileOut",
    "AdminRefreshRequest",
    "AdminRoleBrief",
    "AdminTokenPair",
    "validate_admin_password_strength",
]
