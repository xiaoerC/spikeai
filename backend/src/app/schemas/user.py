"""C 端用户资料、资料更新与邀请统计强类型 Pydantic v2 Schema。

Usage:
    from app.schemas.user import InviteSummaryData, UpdateProfileRequest, UserProfileData
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

_ALLOWED_AVATAR_PREFIXES = ("/", "http://", "https://")


class UserProfileData(BaseModel):
    """C 端用户完整资料与双币余额快照。"""

    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID = Field(..., description="用户唯一标识")
    email: str = Field(..., description="用户注册邮箱")
    username: str = Field(..., description="用户展示昵称")
    is_custom_username: bool = Field(..., description="是否已自定义昵称")
    avatar_url: str = Field(default="", description="头像受控代理路径或 URL")
    bio: str = Field(default="", description="个人简介")
    invite_code: str = Field(..., description="用户专属邀请码")
    vip_level: int = Field(..., ge=0, description="会员等级")
    player_level: int = Field(..., ge=1, description="玩家等级")
    player_xp: int = Field(..., ge=0, description="玩家经验值")
    creator_level: int = Field(..., ge=1, description="创作者等级")
    creator_xp: int = Field(..., ge=0, description="创作者经验值")
    badges: list[str] = Field(default_factory=list, description="已解锁勋章代码列表")
    star_coins: int = Field(..., ge=0, description="星元余额")
    moon_gems: int = Field(..., ge=0, description="月华余额")
    created_at: datetime = Field(..., description="账号注册时间 (UTC)")


class UpdateProfileRequest(BaseModel):
    """更新 C 端用户公开资料请求体。"""

    username: str | None = Field(
        default=None,
        min_length=2,
        max_length=64,
        description="新展示昵称 (2-64 字符)",
    )
    avatar_url: str | None = Field(
        default=None,
        max_length=1024,
        description="头像受控路径或 HTTP(S) URL",
    )
    bio: str | None = Field(
        default=None,
        max_length=500,
        description="个人简介 (最多 500 字符)",
    )

    @field_validator("username", mode="before")
    @classmethod
    def normalize_username(cls, value: object) -> object:
        """去除昵称首尾空白, 禁止仅由空白字符组成。"""
        if value is None or not isinstance(value, str):
            return value
        cleaned = value.strip()
        if not cleaned:
            msg = "昵称不能为空白字符"
            raise ValueError(msg)
        return cleaned

    @field_validator("avatar_url", mode="before")
    @classmethod
    def validate_avatar_url(cls, value: object) -> object:
        """限制头像地址仅允许空字符串、站内相对路径或 HTTP(S) 链接。"""
        if value is None or not isinstance(value, str):
            return value
        cleaned = value.strip()
        if not cleaned:
            return ""
        if not cleaned.startswith(_ALLOWED_AVATAR_PREFIXES):
            msg = "头像地址必须为站内路径或 http/https 链接"
            raise ValueError(msg)
        return cleaned

    @field_validator("bio", mode="before")
    @classmethod
    def normalize_bio(cls, value: object) -> object:
        """去除简介首尾多余空白。"""
        if value is None or not isinstance(value, str):
            return value
        return value.strip()


class InviteSummaryData(BaseModel):
    """用户邀请裂变统计数据。"""

    invite_code: str = Field(..., description="当前用户专属邀请码")
    invited_count: int = Field(..., ge=0, description="已成功邀请注册的好友人数")
    total_reward_star_coins: int = Field(..., ge=0, description="通过邀请累计获得的星元奖励")
    reward_per_invite: int = Field(default=100, ge=0, description="单次有效邀请奖励星元数")
    invited_by_code: str | None = Field(
        default=None,
        description="当前用户注册时绑定的邀请人邀请码",
    )


__all__ = [
    "InviteSummaryData",
    "UpdateProfileRequest",
    "UserProfileData",
]
