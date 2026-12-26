"""酒馆模块化提示词、采样参数与受控正则预设 SQLAlchemy 2.0 ORM 模型。

全量酒馆预设持久化入数据库, 支持系统默认预设与用户自定义预设隔离及版本化缓存。

Usage:
    from app.models.tavern import TavernPreset
"""

from __future__ import annotations

import uuid
from typing import Any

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
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class TavernPreset(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """酒馆预设配置表 (系统级与用户级统一单轨持久化)。"""

    __tablename__ = "tavern_presets"
    __table_args__ = (
        CheckConstraint("scope IN ('system', 'user')", name="tavern_presets_scope_valid"),
        CheckConstraint("version >= 1", name="tavern_presets_version_positive"),
        Index("ix_tavern_presets_scope_owner", "scope", "owner_user_id", "is_active"),
    )

    scope: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="user",
        server_default="user",
        index=True,
        comment="预设作用域 (system / user)",
    )
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="归属用户 ID (system 预设为空)",
    )
    name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        comment="预设名称",
    )
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="预设风格与用途说明",
    )
    is_default: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        comment="是否为当前作用域默认预设",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
        comment="预设是否启用",
    )
    prompts_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
        comment="模块化提示词槽位定义数组",
    )
    prompt_order_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
        comment="提示词槽位有序编排与开关数组",
    )
    sampling_params_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
        comment="LLM 采样参数配置 (temperature / top_p / max_tokens 等)",
    )
    regex_scripts_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
        comment="输入与输出阶段受控安全正则脚本数组",
    )
    formatting_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
        comment="宏变量与包裹格式配置",
    )
    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
        comment="单调递增预设版本号, 用于 Redis 缓存失效",
    )


__all__ = ["TavernPreset"]
