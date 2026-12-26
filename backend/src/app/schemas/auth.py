"""C 端注册、登录、令牌轮换、登出与改密强类型 Pydantic v2 Schema。

Usage:
    from app.schemas.auth import AuthTokenData, LoginRequest, RegisterRequest
"""

from __future__ import annotations

import re
from typing import Literal, Self

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.schemas.user import UserProfileData

_LETTER_RE = re.compile(r"[A-Za-z]")
_DIGIT_RE = re.compile(r"\d")


def _validate_password_strength(password: str) -> str:
    """校验密码强度: 至少 8 位、不超过 72 字节且同时包含英文字母与数字。"""
    if len(password) < 8:
        msg = "密码长度不得少于 8 位"
        raise ValueError(msg)
    if len(password.encode("utf-8")) > 72:
        msg = "密码 UTF-8 编码长度不得超过 72 字节"
        raise ValueError(msg)
    if not _LETTER_RE.search(password) or not _DIGIT_RE.search(password):
        msg = "密码必须同时包含英文字母与数字"
        raise ValueError(msg)
    return password


class RegisterRequest(BaseModel):
    """C 端邮箱注册请求体。"""

    email: EmailStr = Field(..., description="注册邮箱 (不区分大小写)")
    password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="登录密码 (至少 8 位且包含字母与数字)",
    )
    username: str | None = Field(
        default=None,
        min_length=2,
        max_length=64,
        description="可选自定义展示昵称",
    )
    invite_code: str | None = Field(
        default=None,
        max_length=32,
        description="可选邀请人邀请码",
    )

    @field_validator("email", mode="after")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        """统一将邮箱归一化为小写并去除首尾空白。"""
        return str(value).strip().lower()

    @field_validator("password", mode="after")
    @classmethod
    def check_password(cls, value: str) -> str:
        """执行注册密码复杂度校验。"""
        return _validate_password_strength(value)

    @field_validator("username", mode="before")
    @classmethod
    def normalize_optional_username(cls, value: object) -> object:
        """空白可选昵称归一为 None, 非空值去除首尾空白。"""
        if value is None or not isinstance(value, str):
            return value
        cleaned = value.strip()
        return cleaned if cleaned else None

    @field_validator("invite_code", mode="before")
    @classmethod
    def normalize_invite_code(cls, value: object) -> object:
        """空白邀请码归一为 None, 非空邀请码统一大写。"""
        if value is None or not isinstance(value, str):
            return value
        cleaned = value.strip().upper()
        return cleaned if cleaned else None


class LoginRequest(BaseModel):
    """C 端邮箱密码登录请求体。"""

    email: EmailStr = Field(..., description="注册邮箱")
    password: str = Field(..., min_length=1, max_length=128, description="登录密码")

    @field_validator("email", mode="after")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        """统一将登录邮箱归一化为小写。"""
        return str(value).strip().lower()


class RefreshTokenRequest(BaseModel):
    """Refresh Token 轮换换取新双令牌请求体。"""

    refresh_token: str = Field(
        ...,
        min_length=16,
        max_length=512,
        description="当前有效的 Refresh Token",
    )

    @field_validator("refresh_token", mode="before")
    @classmethod
    def strip_refresh_token(cls, value: object) -> object:
        """去除 Refresh Token 首尾空白。"""
        if isinstance(value, str):
            return value.strip()
        return value


class LogoutRequest(BaseModel):
    """C 端登出请求体。"""

    refresh_token: str | None = Field(
        default=None,
        max_length=512,
        description="待同步吊销的 Refresh Token (可选)",
    )

    @field_validator("refresh_token", mode="before")
    @classmethod
    def normalize_refresh_token(cls, value: object) -> object:
        """空白值归一为 None。"""
        if value is None or not isinstance(value, str):
            return value
        cleaned = value.strip()
        return cleaned if cleaned else None


class ChangePasswordRequest(BaseModel):
    """已登录用户修改密码请求体。"""

    current_password: str = Field(..., min_length=1, max_length=128, description="当前密码")
    new_password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="新密码 (至少 8 位且包含字母与数字)",
    )

    @field_validator("new_password", mode="after")
    @classmethod
    def check_new_password(cls, value: str) -> str:
        """执行新密码复杂度校验。"""
        return _validate_password_strength(value)

    @model_validator(mode="after")
    def ensure_password_changed(self) -> Self:
        """禁止新密码与当前密码完全一致。"""
        if self.new_password == self.current_password:
            msg = "新密码不能与当前密码相同"
            raise ValueError(msg)
        return self


class AuthTokenData(BaseModel):
    """C 端认证成功返回的双令牌与用户快照载荷。"""

    access_token: str = Field(..., description="短期有效的 C 端 JWT Access Token")
    refresh_token: str = Field(..., description="用于轮换续期的 Refresh Token")
    token_type: Literal["bearer"] = Field(default="bearer", description="HTTP 认证令牌类型")
    expires_in: int = Field(..., ge=1, description="Access Token 有效时长 (秒)")
    user: UserProfileData = Field(..., description="当前认证用户资料与余额快照")


class LogoutData(BaseModel):
    """登出执行结果载荷。"""

    revoked: bool = Field(default=True, description="当前令牌会话是否已吊销")


__all__ = [
    "AuthTokenData",
    "ChangePasswordRequest",
    "LoginRequest",
    "LogoutData",
    "LogoutRequest",
    "RefreshTokenRequest",
    "RegisterRequest",
]
