"""社区榜单、创作者主页、题材标签专题与公开预设广场强类型 Schema。

Usage:
    from app.schemas.community import (
        CommunityLeaderboardsData,
        CommunityTagsDirectoryData,
        CreatorPublicProfileData,
    )
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.character import CharacterListItem
from app.schemas.tavern import TavernPresetData

LeaderboardPeriod = Literal["all", "week", "month"]


class CreatorLeaderboardItem(BaseModel):
    """创作者排行榜单项 (基于真实角色卡、粉丝与打赏流水聚合)。"""

    user_id: uuid.UUID = Field(..., description="创作者用户 ID")
    username: str = Field(..., description="创作者昵称")
    avatar_url: str = Field(default="", description="创作者头像地址")
    bio: str = Field(default="", description="创作者简介")
    creator_level: int = Field(default=1, ge=1, description="创作者等级")
    character_count: int = Field(default=0, ge=0, description="公开角色卡总数")
    follower_count: int = Field(default=0, ge=0, description="真实粉丝关注数")
    total_chats: int = Field(default=0, ge=0, description="名下公开角色累计对话数")
    total_tips: int = Field(default=0, ge=0, description="名下公开角色累计获赏额")
    hot_score_sum: float = Field(default=0.0, ge=0.0, description="名下角色综合热度总和")


class CommunityLeaderboardsData(BaseModel):
    """社区角色榜与创作者榜综合聚合响应。"""

    period: LeaderboardPeriod = Field(
        default="all", description="榜单时间维度 (all / week / month)"
    )
    generated_at: datetime = Field(..., description="榜单生成时间 (UTC)")
    hot_characters: list[CharacterListItem] = Field(
        default_factory=list, description="按综合热度降序排列的角色榜"
    )
    chat_characters: list[CharacterListItem] = Field(
        default_factory=list, description="按累计对话数降序排列的畅聊榜"
    )
    top_creators: list[CreatorLeaderboardItem] = Field(
        default_factory=list, description="按综合影响力排列的创作者榜"
    )


class CreatorPublicProfileData(BaseModel):
    """创作者公开主页完整档案与代表作品。"""

    user_id: uuid.UUID = Field(..., description="创作者用户 ID")
    username: str = Field(..., description="创作者展示昵称")
    avatar_url: str = Field(default="", description="创作者头像地址")
    bio: str = Field(default="", description="创作者个人简介")
    creator_level: int = Field(default=1, ge=1, description="创作者等级")
    player_level: int = Field(default=1, ge=1, description="玩家等级")
    follower_count: int = Field(default=0, ge=0, description="真实粉丝关注数")
    is_following: bool = Field(default=False, description="当前访问者是否已关注该创作者")
    character_count: int = Field(default=0, ge=0, description="公开上架角色卡数")
    total_chats: int = Field(default=0, ge=0, description="累计被对话次数")
    total_messages: int = Field(default=0, ge=0, description="累计产生消息轮次")
    total_likes: int = Field(default=0, ge=0, description="累计获赞数")
    total_tips: int = Field(default=0, ge=0, description="累计获赏总额")
    joined_at: datetime = Field(..., description="注册加入时间 (UTC)")
    characters: list[CharacterListItem] = Field(
        default_factory=list, description="创作者已公开发布的角色卡列表"
    )


class CommunityCategoryItem(BaseModel):
    """题材分类专题聚合项。"""

    category: str = Field(..., description="分类标识")
    character_count: int = Field(default=0, ge=0, description="公开作品数量")
    total_chats: int = Field(default=0, ge=0, description="该题材累计对话数")
    sample_cover_url: str = Field(default="", description="代表作品海报封面地址")
    sample_character_name: str = Field(default="", description="代表作品角色名")


class CommunityTagItem(BaseModel):
    """热门标签专题聚合项。"""

    tag: str = Field(..., description="标签名称")
    character_count: int = Field(default=0, ge=0, description="包含该标签的公开作品数")
    sample_cover_url: str = Field(default="", description="代表作品海报封面地址")


class CommunityTagsDirectoryData(BaseModel):
    """全站题材专题与热门标签全目录聚合响应。"""

    total_published_characters: int = Field(default=0, ge=0, description="全站公开角色卡总数")
    categories: list[CommunityCategoryItem] = Field(
        default_factory=list, description="各题材分类作品统计与代表封面"
    )
    tags: list[CommunityTagItem] = Field(
        default_factory=list, description="全站公开标签按热度降序列表"
    )


class PublicTavernPresetListData(BaseModel):
    """公开系统酒馆预设广场只读响应。"""

    items: list[TavernPresetData] = Field(
        default_factory=list, description="全部启用态系统内置酒馆预设"
    )


__all__ = [
    "CommunityCategoryItem",
    "CommunityLeaderboardsData",
    "CommunityTagItem",
    "CommunityTagsDirectoryData",
    "CreatorLeaderboardItem",
    "CreatorPublicProfileData",
    "LeaderboardPeriod",
    "PublicTavernPresetListData",
]
