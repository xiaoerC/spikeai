"""角色卡、指标统计、用户互动、评论与创作者关注 SQLAlchemy 2.0 ORM 模型。

统一承载 SillyTavern V2/V3 角色卡核心字段、审核状态机、热度指标与真实互动关系。

Usage:
    from app.models.character import Character, CharacterMetrics
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Character(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """角色卡主表 (兼容 SillyTavern V2/V3 规范与平台审核状态机)。"""

    __tablename__ = "characters"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'published', 'private', 'banned', 'deleted')",
            name="characters_status_valid",
        ),
        CheckConstraint(
            "spec_version IN ('v2', 'v3')",
            name="characters_spec_version_valid",
        ),
        Index("ix_characters_status_created", "status", "created_at"),
        Index("ix_characters_creator_status", "creator_id", "status"),
    )

    creator_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="创作者用户 ID",
    )
    name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        index=True,
        comment="角色名称",
    )
    tagline: Mapped[str] = mapped_column(
        String(280),
        nullable=False,
        default="",
        server_default="",
        comment="一句话简介 / 卡片副标题",
    )
    category: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="fantasy",
        server_default="fantasy",
        index=True,
        comment="角色题材分类",
    )
    avatar_url: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="竖版海报封面 / 头像受控代理路径",
    )
    banner_url: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="详情页横幅受控代理路径",
    )
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="角色人设描述 (ST description)",
    )
    personality: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="性格摘要 (ST personality)",
    )
    scenario: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="当前场景与世界观设定 (ST scenario)",
    )
    first_message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="首条开场白 (ST first_mes)",
    )
    alternate_greetings: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
        comment="备用开场白列表 (ST alternate_greetings)",
    )
    example_dialogues: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="示例对话模板 (ST mes_example)",
    )
    system_prompt: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="角色级系统提示词 (ST system_prompt)",
    )
    post_history_instructions: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="历史消息后指令 (ST post_history_instructions)",
    )
    creator_notes: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="创作者说明 (ST creator_notes)",
    )
    prologue_html: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="详情页受控展示序言 HTML (前端必须经 DOMPurify/沙箱净化)",
    )
    tags: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
        comment="角色标签数组",
    )
    extensions: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
        comment="SillyTavern 扩展元数据 (音频、立绘、定制项)",
    )
    character_version: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="1.0.0",
        server_default="1.0.0",
        comment="角色卡版本号",
    )
    spec_version: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="v3",
        server_default="v3",
        comment="兼容规范版本 (v2 / v3)",
    )
    is_nsfw: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        comment="是否成人敏感分级",
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="draft",
        server_default="draft",
        index=True,
        comment="发布审核状态 (draft / published / private / banned / deleted)",
    )
    review_note: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        default="",
        server_default="",
        comment="运营审核与下架说明",
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="首次公开上架时间 (UTC)",
    )
    source_card_sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="",
        server_default="",
        comment="导入 PNG/JSON 角色卡内容 SHA-256 摘要",
    )

    metrics: Mapped[CharacterMetrics | None] = relationship(
        "CharacterMetrics",
        back_populates="character",
        uselist=False,
        cascade="all, delete-orphan",
    )


class CharacterMetrics(TimestampMixin, Base):
    """角色卡聚合统计指标与热度分表 (1:1 拆分以降低主表写竞争)。"""

    __tablename__ = "character_metrics"
    __table_args__ = (
        CheckConstraint("view_count >= 0", name="char_metrics_views_non_negative"),
        CheckConstraint("chat_count >= 0", name="char_metrics_chats_non_negative"),
        CheckConstraint("message_count >= 0", name="char_metrics_msgs_non_negative"),
        CheckConstraint("like_count >= 0", name="char_metrics_likes_non_negative"),
        CheckConstraint("favorite_count >= 0", name="char_metrics_favs_non_negative"),
        CheckConstraint("comment_count >= 0", name="char_metrics_comments_non_negative"),
        CheckConstraint("rating_count >= 0", name="char_metrics_rating_cnt_non_negative"),
        CheckConstraint("rating_sum >= 0", name="char_metrics_rating_sum_non_negative"),
        CheckConstraint("tip_total_coins >= 0", name="char_metrics_tips_non_negative"),
    )

    character_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("characters.id", ondelete="CASCADE"),
        primary_key=True,
        comment="关联角色卡 ID",
    )
    view_count: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
        server_default="0",
        comment="详情页累计浏览数",
    )
    chat_count: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
        server_default="0",
        comment="累计创建对话会话数",
    )
    message_count: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
        server_default="0",
        comment="累计对话消息轮次数",
    )
    like_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="点赞数",
    )
    favorite_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="收藏数",
    )
    comment_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="有效评论数",
    )
    rating_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="评分人数",
    )
    rating_sum: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="评分总分 (单次 1-5 分)",
    )
    tip_total_coins: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
        server_default="0",
        comment="累计获赏星元总额",
    )
    hot_score: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.0,
        server_default="0",
        index=True,
        comment="综合热度排序分",
    )

    character: Mapped[Character] = relationship("Character", back_populates="metrics")


class CharacterInteraction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """用户与角色卡点赞、收藏与评分唯一互动状态表。"""

    __tablename__ = "character_interactions"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "character_id",
            name="uq_char_interactions_user_char",
        ),
        CheckConstraint(
            "rating IS NULL OR (rating >= 1 AND rating <= 5)",
            name="char_interactions_rating_range",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="互动用户 ID",
    )
    character_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("characters.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="目标角色卡 ID",
    )
    is_liked: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        comment="是否已点赞",
    )
    is_favorited: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        comment="是否已收藏",
    )
    rating: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="1-5 星评分 (未评分为 NULL)",
    )


class CharacterComment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """角色卡评论与回复表。"""

    __tablename__ = "character_comments"
    __table_args__ = (Index("ix_char_comments_char_created", "character_id", "created_at"),)

    character_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("characters.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="关联角色卡 ID",
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="评论用户 ID",
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("character_comments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="父评论 ID (用于楼中楼回复)",
    )
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="评论纯文本正文",
    )
    is_deleted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        comment="是否已软删除",
    )


class CharacterFollow(UUIDPrimaryKeyMixin, Base):
    """创作者真实关注关系表。"""

    __tablename__ = "character_follows"
    __table_args__ = (
        UniqueConstraint("follower_id", "creator_id", name="uq_char_follows_pair"),
        CheckConstraint("follower_id != creator_id", name="char_follows_no_self_follow"),
    )

    follower_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="关注者用户 ID",
    )
    creator_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="被关注的创作者用户 ID",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        nullable=False,
        comment="关注时间 (UTC)",
    )


__all__ = [
    "Character",
    "CharacterComment",
    "CharacterFollow",
    "CharacterInteraction",
    "CharacterMetrics",
]
