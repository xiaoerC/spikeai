"""单轨世界书与 pgvector 向量条目 SQLAlchemy 2.0 ORM 模型。

独立世界书与角色卡导入的内嵌世界书统一落入本模块单轨存储, 支持 Aho-Corasick 关键词扫描
与 pgvector HNSW 余弦相似度混合召回。

Usage:
    from app.models.world_book import WorldBook, WorldBookEntry
"""

from __future__ import annotations

import uuid
from typing import Final

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

WORLDBOOK_EMBEDDING_DIM: Final[int] = 1536


class WorldBook(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """单轨世界书主表 (可归属个人全局或绑定至特定角色卡)。"""

    __tablename__ = "world_books"
    __table_args__ = (
        CheckConstraint("scan_depth >= 1 AND scan_depth <= 50", name="wb_scan_depth_range"),
        CheckConstraint(
            "token_budget >= 128 AND token_budget <= 32768",
            name="wb_token_budget_range",
        ),
        CheckConstraint(
            "max_recursion_depth >= 0 AND max_recursion_depth <= 3",
            name="wb_recursion_depth_range",
        ),
        CheckConstraint("version >= 1", name="wb_version_positive"),
        Index("ix_world_books_owner_public", "owner_user_id", "is_public"),
    )

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="世界书所有者用户 ID",
    )
    character_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("characters.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="绑定的角色卡 ID (为空表示全局或独立世界书)",
    )
    name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        comment="世界书名称",
    )
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="世界书用途与设定说明",
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        index=True,
        comment="是否公开给其他会话或角色复用",
    )
    scan_depth: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=6,
        server_default="6",
        comment="关键词扫描回顾消息轮次数",
    )
    token_budget: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=2048,
        server_default="2048",
        comment="单轮召回注入 Token 上限",
    )
    recursive_scan: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        comment="是否允许命中条目触发二级递归扫描",
    )
    max_recursion_depth: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=2,
        server_default="2",
        comment="最大递归扫描层数 (0-3)",
    )
    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
        comment="单调递增版本号, 用于自动机缓存失效",
    )

    entries: Mapped[list[WorldBookEntry]] = relationship(
        "WorldBookEntry",
        back_populates="world_book",
        cascade="all, delete-orphan",
        order_by="WorldBookEntry.insertion_order.asc()",
    )


class WorldBookEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """世界书词条表 (含主/次关键词、常驻开关与 pgvector 语义向量)。"""

    __tablename__ = "world_book_entries"
    __table_args__ = (
        CheckConstraint(
            "selective_logic IN ('and_any', 'and_all', 'not_any', 'not_all')",
            name="wb_entries_selective_logic_valid",
        ),
        CheckConstraint(
            "position IN ('before_char', 'after_char', 'before_an', 'after_an', 'at_depth')",
            name="wb_entries_position_valid",
        ),
        CheckConstraint("depth >= 0 AND depth <= 50", name="wb_entries_depth_range"),
        CheckConstraint("token_count >= 0", name="wb_entries_token_count_non_negative"),
        Index(
            "ix_wb_entries_book_enabled_order",
            "world_book_id",
            "enabled",
            "insertion_order",
        ),
    )

    world_book_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("world_books.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="所属世界书 ID",
    )
    title: Mapped[str] = mapped_column(
        String(160),
        nullable=False,
        default="",
        server_default="",
        comment="条目名称 / 备注标题",
    )
    keys: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
        comment="主触发关键词数组",
    )
    secondary_keys: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
        comment="次级过滤关键词数组",
    )
    selective: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        comment="是否启用次级关键词逻辑校验",
    )
    selective_logic: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="and_any",
        server_default="and_any",
        comment="次级关键词匹配逻辑 (and_any / and_all / not_any / not_all)",
    )
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="注入提示词的世界观条目正文",
    )
    content_digest: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="",
        server_default="",
        comment="正文 SHA-256 摘要, 用于按需触发重向量化",
    )
    constant: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        comment="是否无条件常驻注入",
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
        comment="条目是否启用",
    )
    insertion_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=100,
        server_default="100",
        comment="同优先级下的升序插入顺序",
    )
    position: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="before_char",
        server_default="before_char",
        comment="提示词管线注入锚点位置",
    )
    depth: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=4,
        server_default="4",
        comment="当 position=at_depth 时的对话深度",
    )
    token_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="条目估算 Token 占用量",
    )
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(WORLDBOOK_EMBEDDING_DIM),
        nullable=True,
        comment="pgvector 1536 维语义检索向量 (为空时优雅降级至关键词召回)",
    )

    world_book: Mapped[WorldBook] = relationship("WorldBook", back_populates="entries")


__all__ = ["WORLDBOOK_EMBEDDING_DIM", "WorldBook", "WorldBookEntry"]
