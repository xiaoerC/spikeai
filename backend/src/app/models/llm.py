"""多协议加密 LLM 渠道与规范化模型目录 SQLAlchemy 2.0 ORM 模型。

渠道凭据一律经 ``MultiFernet`` 加密存储于 ``encrypted_api_key``,
模型列表从非结构化 JSON 独立为强类型规范化 ``llm_models`` 表。

Usage:
    from app.models.llm import LLMModel, LLMProvider
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class LLMProvider(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """上游 LLM 渠道配置表 (支持 OpenAI / Anthropic / Gemini / Ollama)。"""

    __tablename__ = "llm_providers"
    __table_args__ = (
        CheckConstraint(
            "provider_type IN ('openai', 'anthropic', 'gemini', 'ollama')",
            name="llm_providers_type_valid",
        ),
        CheckConstraint(
            "timeout_seconds >= 5 AND timeout_seconds <= 300",
            name="llm_providers_timeout_range",
        ),
        CheckConstraint(
            "last_health_status IN ('unknown', 'healthy', 'degraded', 'down')",
            name="llm_providers_health_valid",
        ),
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        unique=True,
        comment="渠道唯一标识名称",
    )
    provider_type: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        index=True,
        comment="协议类型 (openai / anthropic / gemini / ollama)",
    )
    base_url: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        comment="经 network_guard 校验后的上游接口基址",
    )
    encrypted_api_key: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="MultiFernet 加密后的渠道 API Key 密文",
    )
    api_key_masked: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="",
        server_default="",
        comment="脱敏掩码展示文本 (绝不存明文)",
    )
    custom_headers_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
        comment="可选自定义出站 HTTP 请求头",
    )
    timeout_seconds: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=60,
        server_default="60",
        comment="上游单次流式请求超时秒数",
    )
    allow_local_ollama: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        comment="是否允许受控本地 Ollama 白名单地址",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
        index=True,
        comment="渠道是否启用",
    )
    priority: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=100,
        server_default="100",
        comment="同模型路由排序权重",
    )
    last_health_status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="unknown",
        server_default="unknown",
        comment="最近探活健康状态 (unknown / healthy / degraded / down)",
    )
    last_health_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="最近健康探活时间 (UTC)",
    )

    models: Mapped[list[LLMModel]] = relationship(
        "LLMModel",
        back_populates="provider",
        cascade="all, delete-orphan",
    )


class LLMModel(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """规范化 LLM 模型目录、计费单价与能力元数据表。"""

    __tablename__ = "llm_models"
    __table_args__ = (
        UniqueConstraint("provider_id", "model_key", name="uq_llm_models_provider_key"),
        CheckConstraint(
            "tier IN ('free', 'standard', 'pro', 'reasoning')",
            name="llm_models_tier_valid",
        ),
        CheckConstraint("currency IN ('star', 'moon')", name="llm_models_currency_valid"),
        CheckConstraint("cost_per_turn >= 0", name="llm_models_cost_non_negative"),
        CheckConstraint("input_price_per_1k >= 0", name="llm_models_in_price_non_negative"),
        CheckConstraint("output_price_per_1k >= 0", name="llm_models_out_price_non_negative"),
        CheckConstraint("context_window >= 1024", name="llm_models_ctx_min"),
        CheckConstraint("max_output_tokens >= 128", name="llm_models_max_out_min"),
        Index("ix_llm_models_public_enabled_sort", "is_public", "is_enabled", "sort_order"),
    )

    provider_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("llm_providers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="所属 LLM 渠道 ID",
    )
    model_key: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        comment="上游真实模型名称 / ID",
    )
    display_name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        comment="面向前端展示的模型名称",
    )
    tier: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="standard",
        server_default="standard",
        comment="模型档位 (free / standard / pro / reasoning)",
    )
    currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="star",
        server_default="star",
        comment="计费币种 (star / moon)",
    )
    cost_per_turn: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=10,
        server_default="10",
        comment="单轮流式对话预冻结基准额度",
    )
    input_price_per_1k: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
        comment="每千输入 Token 实耗结算单价",
    )
    output_price_per_1k: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=2,
        server_default="2",
        comment="每千输出 Token 实耗结算单价",
    )
    context_window: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=32768,
        server_default="32768",
        comment="模型最大上下文窗口 Token 数",
    )
    max_output_tokens: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=4096,
        server_default="4096",
        comment="单次最大生成 Token 数",
    )
    supports_reasoning: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        comment="是否支持思考链输出",
    )
    supports_embedding: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        comment="是否支持世界书向量化 Embedding",
    )
    is_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
        index=True,
        comment="模型是否启用",
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
        index=True,
        comment="是否对 C 端用户公开可见",
    )
    default_preset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tavern_presets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="默认绑定的系统酒馆预设 ID",
    )
    sort_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=100,
        server_default="100",
        comment="列表展示排序权重",
    )

    provider: Mapped[LLMProvider] = relationship("LLMProvider", back_populates="models")


__all__ = ["LLMModel", "LLMProvider"]
