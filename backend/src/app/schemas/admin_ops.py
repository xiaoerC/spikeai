"""管理后台运营总览、C 端用户治理与 LLM 渠道模型 Pydantic v2 模型。

所有接口出参均强类型具名化, 模型渠道输出严格仅暴露脱敏掩码 ``api_key_masked`` 与 ``has_api_key``,
绝不包含任何明文或密文凭据字段。

Usage:
    from app.schemas.admin_ops import AdminDashboardOverviewOut, AdminLLMProviderOut
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

type CUserStatus = Literal["active", "disabled", "deleted"]
type ProviderType = Literal["openai", "anthropic", "gemini", "ollama"]
type HealthStatus = Literal["unknown", "healthy", "degraded", "down"]
type ModelTier = Literal["free", "standard", "pro", "reasoning"]
type CurrencyType = Literal["star", "moon"]


def _strip_text(value: object) -> object:
    """前置去除字符串首尾空白, 配合 ``min_length`` 拦截纯空白输入。"""
    return value.strip() if isinstance(value, str) else value


TrimmedStr = Annotated[str, BeforeValidator(_strip_text)]


class AdminOpsActionAck(BaseModel):
    """后台运营写操作通用确认响应。"""

    affected_id: uuid.UUID = Field(description="受影响资源 ID")
    detail: str = Field(description="操作结果摘要")


# ---------------------------------------------------------------------------
# 一、运营仪表盘总览
# ---------------------------------------------------------------------------


class DashboardTrendPoint(BaseModel):
    """单日运营指标与双币流水趋势点 (UTC)。"""

    day: str = Field(description="统计日期 (YYYY-MM-DD, UTC)")
    new_users: int = Field(ge=0, description="当日新增 C 端用户数")
    chat_messages: int = Field(ge=0, description="当日新增有效对话消息数")
    star_volume: int = Field(ge=0, description="当日星元流水绝对总额")
    moon_volume: int = Field(ge=0, description="当日月华流水绝对总额")


class AdminDashboardOverviewOut(BaseModel):
    """运营仪表盘核心实时聚合总览。"""

    total_users: int = Field(ge=0, description="C 端总注册用户数")
    today_new_users: int = Field(ge=0, description="今日新增 C 端用户数 (UTC)")
    published_characters: int = Field(ge=0, description="已公开上架角色卡数")
    draft_characters: int = Field(ge=0, description="待审/草稿状态角色卡数")
    banned_characters: int = Field(ge=0, description="已下架封禁角色卡数")
    total_chat_sessions: int = Field(ge=0, description="累计对话会话总数")
    total_chat_messages: int = Field(ge=0, description="累计有效对话消息总数")
    total_star_coins_circulation: int = Field(ge=0, description="全站星元流通余额总额")
    total_moon_gems_circulation: int = Field(ge=0, description="全站月华流通余额总额")
    active_llm_providers: int = Field(ge=0, description="当前在线启用模型渠道数")
    enabled_llm_models: int = Field(ge=0, description="当前启用模型目录数")
    trend_7d: list[DashboardTrendPoint] = Field(
        default_factory=list, description="近 7 日活跃与资金流水趋势点列表 (按日期升序)"
    )
    generated_at: datetime = Field(description="指标聚合生成时间 (UTC)")


# ---------------------------------------------------------------------------
# 二、C 端用户治理
# ---------------------------------------------------------------------------


class AdminCUserItemOut(BaseModel):
    """C 端用户列表条目输出 (含资料与双币余额快照)。"""

    id: uuid.UUID = Field(description="用户 ID")
    email: str = Field(description="注册邮箱")
    username: str = Field(default="", description="用户展示昵称")
    avatar_url: str = Field(default="", description="头像路径")
    status: CUserStatus = Field(description="账号状态 (active / disabled / deleted)")
    token_version: int = Field(ge=1, description="当前令牌版本号")
    vip_level: int = Field(ge=0, description="会员等级")
    player_level: int = Field(ge=1, description="玩家等级")
    creator_level: int = Field(ge=1, description="创作者等级")
    star_coins: int = Field(ge=0, description="星元余额")
    moon_gems: int = Field(ge=0, description="月华余额")
    invite_code: str = Field(description="专属邀请码")
    created_at: datetime = Field(description="注册时间 (UTC)")
    updated_at: datetime = Field(description="最近更新时间 (UTC)")


class AdminCUserDetailOut(AdminCUserItemOut):
    """C 端用户完整档案详情输出。"""

    bio: str = Field(default="", description="个人简介")
    player_xp: int = Field(ge=0, description="玩家经验值")
    creator_xp: int = Field(ge=0, description="创作者经验值")
    badges: list[str] = Field(default_factory=list, description="已解锁勋章代码列表")
    invited_by_id: uuid.UUID | None = Field(default=None, description="邀请人用户 ID")
    wallet_version: int = Field(ge=0, description="钱包变更版本号")
    character_count: int = Field(ge=0, description="创作角色卡数 (不含已删除)")
    chat_session_count: int = Field(ge=0, description="累计对话会话数")


class AdminCUserStatusUpdateRequest(BaseModel):
    """变更 C 端用户启用/禁用状态请求。"""

    status: Literal["active", "disabled"] = Field(description="目标账号状态 (active / disabled)")
    reason: TrimmedStr = Field(default="", max_length=500, description="运营操作事由说明")


class AdminCUserStatusOut(BaseModel):
    """C 端用户状态变更结果响应。"""

    id: uuid.UUID = Field(description="用户 ID")
    email: str = Field(description="用户邮箱")
    previous_status: CUserStatus = Field(description="变更前状态")
    status: CUserStatus = Field(description="变更后状态")
    token_version: int = Field(ge=1, description="变更后令牌版本号")
    sessions_revoked: bool = Field(description="是否已触发全端令牌版本号递增与会话吊销")
    updated_at: datetime = Field(description="更新时间 (UTC)")


# ---------------------------------------------------------------------------
# 三、多协议加密模型渠道、目录与沙箱测试
# ---------------------------------------------------------------------------


class AdminLLMProviderOut(BaseModel):
    """模型渠道输出 (严格仅含掩码与布尔标记, 严禁回显明文或密文 API Key)。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(description="渠道 ID")
    name: str = Field(description="渠道唯一名称")
    provider_type: ProviderType = Field(description="协议类型")
    base_url: str = Field(description="上游接口基址")
    api_key_masked: str = Field(default="", description="API Key 脱敏掩码")
    has_api_key: bool = Field(default=False, description="是否已配置加密 API Key")
    custom_headers_json: dict[str, Any] = Field(default_factory=dict, description="自定义请求头")
    timeout_seconds: int = Field(ge=5, le=300, description="上游超时秒数")
    allow_local_ollama: bool = Field(description="是否允许受控本地 Ollama 地址")
    is_active: bool = Field(description="渠道是否启用")
    priority: int = Field(description="路由优先级权重")
    last_health_status: HealthStatus = Field(description="最近探活健康状态")
    last_health_checked_at: datetime | None = Field(default=None, description="最近探活时间 (UTC)")
    model_count: int = Field(default=0, ge=0, description="下属模型数量")
    created_at: datetime = Field(description="创建时间 (UTC)")
    updated_at: datetime = Field(description="更新时间 (UTC)")


class AdminLLMProviderCreateRequest(BaseModel):
    """创建加密 LLM 渠道请求。"""

    name: TrimmedStr = Field(min_length=1, max_length=100, description="渠道唯一标识名称")
    provider_type: ProviderType = Field(description="协议类型 (openai/anthropic/gemini/ollama)")
    base_url: TrimmedStr = Field(min_length=1, max_length=500, description="上游接口基址")
    api_key: TrimmedStr = Field(default="", max_length=2048, description="明文 API Key (加密落库)")
    custom_headers_json: dict[str, str] = Field(default_factory=dict, description="自定义请求头")
    timeout_seconds: int = Field(default=60, ge=5, le=300, description="请求超时秒数")
    allow_local_ollama: bool = Field(default=False, description="Ollama 本地受控白名单开关")
    is_active: bool = Field(default=True, description="渠道是否启用")
    priority: int = Field(default=100, ge=0, le=10000, description="路由排序权重")


class AdminLLMProviderUpdateRequest(BaseModel):
    """更新加密 LLM 渠道请求 (api_key 传 None 时保持既有密文不变)。"""

    name: TrimmedStr | None = Field(default=None, min_length=1, max_length=100, description="名称")
    provider_type: ProviderType | None = Field(default=None, description="协议类型")
    base_url: TrimmedStr | None = Field(
        default=None, min_length=1, max_length=500, description="上游基址"
    )
    api_key: TrimmedStr | None = Field(
        default=None, max_length=2048, description="新 API Key (留空或 None 保持原密文)"
    )
    clear_api_key: bool = Field(default=False, description="是否显式清空已保存 API Key")
    custom_headers_json: dict[str, str] | None = Field(default=None, description="自定义请求头")
    timeout_seconds: int | None = Field(default=None, ge=5, le=300, description="超时秒数")
    allow_local_ollama: bool | None = Field(default=None, description="本地 Ollama 白名单开关")
    is_active: bool | None = Field(default=None, description="渠道是否启用")
    priority: int | None = Field(default=None, ge=0, le=10000, description="路由排序权重")


class AdminLLMKeyRotationOut(BaseModel):
    """全站渠道密文零停机轮换结果响应。"""

    total_providers: int = Field(ge=0, description="扫描渠道总数")
    rotated_count: int = Field(ge=0, description="成功重加密至当前首密钥的渠道数")
    skipped_count: int = Field(ge=0, description="无 API Key 跳过轮换的渠道数")
    rotated_at: datetime = Field(description="轮换完成时间 (UTC)")


class AdminLLMProbeOut(BaseModel):
    """渠道安全连通性探活结果响应。"""

    provider_id: uuid.UUID = Field(description="渠道 ID")
    provider_name: str = Field(description="渠道名称")
    health_status: HealthStatus = Field(description="探活判定健康状态")
    http_status: int | None = Field(default=None, description="上游返回 HTTP 状态码")
    latency_ms: int = Field(ge=0, description="探活耗时 (毫秒)")
    detail: str = Field(description="探活结果说明")
    checked_at: datetime = Field(description="探活完成时间 (UTC)")


class AdminLLMModelOut(BaseModel):
    """规范化 LLM 模型目录条目输出。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(description="模型 ID")
    provider_id: uuid.UUID = Field(description="所属渠道 ID")
    provider_name: str | None = Field(default=None, description="所属渠道名称")
    provider_type: ProviderType | None = Field(default=None, description="所属渠道协议")
    model_key: str = Field(description="上游真实模型标识")
    display_name: str = Field(description="前端展示名称")
    tier: ModelTier = Field(description="模型档位")
    currency: CurrencyType = Field(description="计费币种")
    cost_per_turn: int = Field(ge=0, description="单轮预冻结基准额度")
    input_price_per_1k: int = Field(ge=0, description="每千输入 Token 结算单价")
    output_price_per_1k: int = Field(ge=0, description="每千输出 Token 结算单价")
    context_window: int = Field(ge=1024, description="最大上下文窗口")
    max_output_tokens: int = Field(ge=128, description="单次最大输出 Token")
    supports_reasoning: bool = Field(description="是否支持思考链")
    supports_embedding: bool = Field(description="是否支持向量化 Embedding")
    is_enabled: bool = Field(description="模型是否启用")
    is_public: bool = Field(description="是否对 C 端公开")
    default_preset_id: uuid.UUID | None = Field(default=None, description="默认系统预设 ID")
    sort_order: int = Field(description="展示排序权重")
    created_at: datetime = Field(description="创建时间 (UTC)")
    updated_at: datetime = Field(description="更新时间 (UTC)")


class AdminLLMModelCreateRequest(BaseModel):
    """创建规范化 LLM 模型请求。"""

    provider_id: uuid.UUID = Field(description="所属渠道 ID")
    model_key: TrimmedStr = Field(min_length=1, max_length=120, description="上游真实模型标识")
    display_name: TrimmedStr = Field(min_length=1, max_length=120, description="展示名称")
    tier: ModelTier = Field(default="standard", description="模型档位")
    currency: CurrencyType = Field(default="star", description="计费币种")
    cost_per_turn: int = Field(default=10, ge=0, description="单轮预冻结额度")
    input_price_per_1k: int = Field(default=1, ge=0, description="每千输入 Token 单价")
    output_price_per_1k: int = Field(default=2, ge=0, description="每千输出 Token 单价")
    context_window: int = Field(default=32768, ge=1024, description="最大上下文窗口")
    max_output_tokens: int = Field(default=4096, ge=128, description="单次最大生成 Token")
    supports_reasoning: bool = Field(default=False, description="是否支持思考链")
    supports_embedding: bool = Field(default=False, description="是否支持 Embedding")
    is_enabled: bool = Field(default=True, description="是否启用")
    is_public: bool = Field(default=True, description="是否对 C 端公开")
    default_preset_id: uuid.UUID | None = Field(default=None, description="默认绑定系统预设 ID")
    sort_order: int = Field(default=100, ge=0, le=100000, description="排序权重")


class AdminLLMModelUpdateRequest(BaseModel):
    """更新规范化 LLM 模型请求。"""

    provider_id: uuid.UUID | None = Field(default=None, description="所属渠道 ID")
    model_key: TrimmedStr | None = Field(
        default=None, min_length=1, max_length=120, description="模型标识"
    )
    display_name: TrimmedStr | None = Field(
        default=None, min_length=1, max_length=120, description="展示名称"
    )
    tier: ModelTier | None = Field(default=None, description="模型档位")
    currency: CurrencyType | None = Field(default=None, description="计费币种")
    cost_per_turn: int | None = Field(default=None, ge=0, description="单轮预冻结额度")
    input_price_per_1k: int | None = Field(default=None, ge=0, description="输入单价")
    output_price_per_1k: int | None = Field(default=None, ge=0, description="输出单价")
    context_window: int | None = Field(default=None, ge=1024, description="上下文窗口")
    max_output_tokens: int | None = Field(default=None, ge=128, description="最大生成 Token")
    supports_reasoning: bool | None = Field(default=None, description="是否支持思考链")
    supports_embedding: bool | None = Field(default=None, description="是否支持 Embedding")
    is_enabled: bool | None = Field(default=None, description="是否启用")
    is_public: bool | None = Field(default=None, description="是否对 C 端公开")
    default_preset_id: uuid.UUID | None = Field(default=None, description="默认系统预设 ID")
    sort_order: int | None = Field(default=None, ge=0, le=100000, description="排序权重")


class AdminLLMSandboxChatRequest(BaseModel):
    """后台模型真实单轮对话沙箱请求。"""

    model_id: uuid.UUID = Field(description="目标 LLM 模型 ID")
    prompt: TrimmedStr = Field(min_length=1, max_length=8000, description="用户输入测试提示词")
    system_prompt: str = Field(default="", max_length=4000, description="可选系统提示词")
    temperature: float = Field(default=0.7, ge=0.0, le=2.0, description="采样温度")
    max_tokens: int = Field(default=512, ge=16, le=8192, description="最大输出 Token 上限")


class AdminLLMSandboxChatOut(BaseModel):
    """后台模型单轮对话沙箱响应。"""

    model_id: uuid.UUID = Field(description="模型 ID")
    model_key: str = Field(description="上游模型标识")
    provider_id: uuid.UUID = Field(description="渠道 ID")
    provider_type: ProviderType = Field(description="渠道协议类型")
    reply: str = Field(description="上游模型返回正文")
    reasoning: str = Field(default="", description="可选模型思考链内容")
    finish_reason: str = Field(default="", description="上游终止原因")
    latency_ms: int = Field(ge=0, description="真实请求耗时 (毫秒)")
    input_tokens: int = Field(ge=0, description="输入 Token 消耗")
    output_tokens: int = Field(ge=0, description="输出 Token 消耗")
    total_tokens: int = Field(ge=0, description="总 Token 消耗")


__all__ = [
    "AdminCUserDetailOut",
    "AdminCUserItemOut",
    "AdminCUserStatusOut",
    "AdminCUserStatusUpdateRequest",
    "AdminDashboardOverviewOut",
    "AdminLLMKeyRotationOut",
    "AdminLLMModelCreateRequest",
    "AdminLLMModelOut",
    "AdminLLMModelUpdateRequest",
    "AdminLLMProbeOut",
    "AdminLLMProviderCreateRequest",
    "AdminLLMProviderOut",
    "AdminLLMProviderUpdateRequest",
    "AdminLLMSandboxChatOut",
    "AdminLLMSandboxChatRequest",
    "AdminOpsActionAck",
    "CUserStatus",
    "CurrencyType",
    "DashboardTrendPoint",
    "HealthStatus",
    "ModelTier",
    "ProviderType",
    "TrimmedStr",
]
