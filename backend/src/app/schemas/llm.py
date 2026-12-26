"""多协议 LLM 网关运行时契约、C 端公开模型目录与渠道探活强类型 Pydantic v2 Schema。

C 端模型目录严禁包含渠道内网地址、明文密钥或任何自定义请求头。

Usage:
    from app.schemas.llm import (
        LLMMessage,
        LLMStreamChunk,
        PublicLLMModelItem,
        PublicLLMModelListData,
        ResolvedLLMTarget,
    )
"""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ProviderType = Literal["openai", "anthropic", "gemini", "ollama"]
ModelTier = Literal["free", "standard", "pro", "reasoning"]
ModelCurrency = Literal["star", "moon"]
LoadLevel = Literal["low", "medium", "high", "unknown"]
ProviderHealthStatus = Literal["unknown", "healthy", "degraded", "down"]
LLMMessageRole = Literal["system", "user", "assistant"]


class LLMMessage(BaseModel):
    """统一多协议对话消息结构。"""

    role: LLMMessageRole = Field(..., description="消息角色 (system / user / assistant)")
    content: str = Field(..., description="消息正文内容")


class LLMStreamChunk(BaseModel):
    """统一流式响应增量分片结构。"""

    delta_text: str = Field(default="", description="可见正文增量片段")
    delta_thinking: str = Field(default="", description="思考链推理增量片段")
    finish_reason: str | None = Field(
        default=None,
        description="终态结束原因 (stop / length / aborted / content_filter)",
    )
    prompt_tokens: int | None = Field(default=None, ge=0, description="输入提示词 Token 统计")
    completion_tokens: int | None = Field(default=None, ge=0, description="生成输出 Token 统计")


class ResolvedLLMTarget(BaseModel):
    """流式对话无 DB 连接态使用的纯内存 LLM 渠道与模型快照。"""

    provider_id: uuid.UUID = Field(..., description="上游 LLM 渠道 ID")
    provider_name: str = Field(..., description="上游渠道唯一名称")
    provider_type: ProviderType = Field(..., description="上游协议类型")
    base_url: str = Field(..., description="上游 API 基址")
    api_key: str = Field(default="", description="内存态已解密渠道密钥 (严禁回显或记录日志)")
    custom_headers: dict[str, str] = Field(
        default_factory=dict,
        description="附加出站 HTTP 请求头",
    )
    timeout_seconds: int = Field(default=60, ge=5, le=300, description="单次上游请求超时秒数")
    allow_local_ollama: bool = Field(
        default=False,
        description="是否允许受控本地 Ollama 白名单地址",
    )
    model_id: uuid.UUID = Field(..., description="平台模型唯一 ID")
    model_key: str = Field(..., description="上游真实模型标识")
    display_name: str = Field(..., description="前端展示模型名称")
    currency: ModelCurrency = Field(..., description="计费币种 (star / moon)")
    cost_per_turn: int = Field(..., ge=0, description="单轮预冻结上限额度")
    input_price_per_1k: int = Field(..., ge=0, description="每千输入 Token 结算单价")
    output_price_per_1k: int = Field(..., ge=0, description="每千输出 Token 结算单价")
    context_window: int = Field(..., ge=1024, description="上下文窗口 Token 上限")
    max_output_tokens: int = Field(..., ge=128, description="单次最大生成 Token 数")
    supports_reasoning: bool = Field(default=False, description="是否支持思考链输出")


class ModelMetricsSnapshot(BaseModel):
    """单个模型的实时透明运行指标快照。"""

    ttft_ms: int | None = Field(default=None, ge=0, description="首字延迟中位数 (毫秒)")
    success_rate: float = Field(default=1.0, ge=0.0, le=1.0, description="近期请求成功率 (0-1)")
    truncation_rate: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="近期最大长度截断率 (0-1)",
    )
    load_level: LoadLevel = Field(
        default="unknown",
        description="当前负载水位 (low / medium / high / unknown)",
    )
    sample_count: int = Field(default=0, ge=0, description="滑动窗口统计样本数")


class PublicLLMModelItem(BaseModel):
    """C 端公开模型目录单项 (零渠道密钥与内网地址泄漏)。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(..., description="模型唯一 ID")
    model_key: str = Field(..., description="模型标准标识")
    display_name: str = Field(..., description="面向前端展示的模型名称")
    tier: ModelTier = Field(..., description="模型档位 (free / standard / pro / reasoning)")
    currency: ModelCurrency = Field(..., description="计费币种 (star / moon)")
    cost_per_turn: int = Field(..., ge=0, description="单轮对话预冻结上限")
    input_price_per_1k: int = Field(..., ge=0, description="每千输入 Token 结算单价")
    output_price_per_1k: int = Field(..., ge=0, description="每千输出 Token 结算单价")
    context_window: int = Field(..., ge=1024, description="上下文窗口长度")
    max_output_tokens: int = Field(..., ge=128, description="单次最大输出 Token 数")
    supports_reasoning: bool = Field(default=False, description="是否支持思考链")
    default_preset_id: uuid.UUID | None = Field(default=None, description="默认绑定酒馆预设 ID")
    sort_order: int = Field(default=100, description="排序权重")
    ttft_ms: int | None = Field(default=None, ge=0, description="近期首字延迟 (毫秒)")
    success_rate: float = Field(default=1.0, ge=0.0, le=1.0, description="近期成功率 (0-1)")
    truncation_rate: float = Field(default=0.0, ge=0.0, le=1.0, description="近期截断率 (0-1)")
    load_level: LoadLevel = Field(default="unknown", description="当前负载水位")
    sample_count: int = Field(default=0, ge=0, description="指标统计样本数")


class PublicLLMModelListData(BaseModel):
    """C 端公开可用模型目录响应体。"""

    items: list[PublicLLMModelItem] = Field(default_factory=list, description="公开可用模型列表")
    total: int = Field(default=0, ge=0, description="模型总数")


class ProviderProbeRequest(BaseModel):
    """渠道连通性探活请求模型。"""

    provider_id: uuid.UUID | None = Field(
        default=None,
        description="既有渠道 ID (变更 base_url 时严禁复用库中密文)",
    )
    provider_type: ProviderType = Field(..., description="渠道协议类型")
    base_url: str = Field(..., min_length=1, max_length=500, description="待探活上游接口基址")
    api_key: str | None = Field(
        default=None,
        max_length=1024,
        description="本次探活显式提供的新明文 API Key",
    )
    custom_headers: dict[str, str] = Field(
        default_factory=dict,
        description="附加自定义 HTTP 请求头",
    )
    timeout_seconds: int = Field(default=15, ge=5, le=120, description="探活超时秒数")
    allow_local_ollama: bool = Field(
        default=False,
        description="是否允许受控本地 Ollama 白名单地址",
    )

    @field_validator("base_url", mode="before")
    @classmethod
    def strip_base_url(cls, value: object) -> object:
        """清除地址首尾空白字符。"""
        if isinstance(value, str):
            return value.strip()
        return value


class ProviderProbeResult(BaseModel):
    """渠道连通性探活结果模型 (绝不回显凭据)。"""

    healthy: bool = Field(..., description="探活是否成功")
    health_status: ProviderHealthStatus = Field(..., description="归一化健康状态")
    latency_ms: int = Field(..., ge=0, description="探活往返耗时 (毫秒)")
    status_code: int | None = Field(default=None, description="上游 HTTP 响应状态码")
    discovered_models: list[str] = Field(
        default_factory=list,
        description="上游发现的可用模型 ID 列表",
    )
    detail: str = Field(default="", description="脱敏探活结果说明")


__all__ = [
    "LLMMessage",
    "LLMMessageRole",
    "LLMStreamChunk",
    "LoadLevel",
    "ModelCurrency",
    "ModelMetricsSnapshot",
    "ModelTier",
    "ProviderHealthStatus",
    "ProviderProbeRequest",
    "ProviderProbeResult",
    "ProviderType",
    "PublicLLMModelItem",
    "PublicLLMModelListData",
    "ResolvedLLMTarget",
]
