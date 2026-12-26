"""酒馆模块化预设、采样参数与受控正则脚本测试强类型 Pydantic v2 Schema。

Usage:
    from app.schemas.tavern import (
        RegexTestRequest,
        RegexTestResult,
        TavernPresetCreateRequest,
        TavernPresetData,
        TavernPresetUpdateRequest,
    )
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

TavernPresetScope = Literal["system", "user"]
PromptRole = Literal["system", "user", "assistant"]
RegexStage = Literal["input", "output", "both"]

_ALLOWED_REGEX_FLAGS = frozenset({"i", "m", "s", "u"})


class PromptSlotSchema(BaseModel):
    """酒馆模块化提示词槽位定义。"""

    model_config = ConfigDict(extra="allow")

    identifier: str = Field(..., min_length=1, max_length=80, description="槽位唯一标识")
    name: str = Field(default="", max_length=120, description="槽位展示名称")
    role: PromptRole = Field(default="system", description="消息角色 (system / user / assistant)")
    content: str = Field(default="", max_length=32000, description="提示词模板正文 (支持宏)")
    marker: bool = Field(default=False, description="是否为内置动态内容占位标记")
    injection_depth: int | None = Field(
        default=None,
        ge=0,
        le=50,
        description="可选按历史倒数深度注入位置",
    )
    enabled: bool = Field(default=True, description="该槽位是否启用")


class PromptOrderItemSchema(BaseModel):
    """酒馆提示词槽位编排顺序项。"""

    model_config = ConfigDict(extra="allow")

    identifier: str = Field(..., min_length=1, max_length=80, description="槽位唯一标识")
    enabled: bool = Field(default=True, description="编排中是否启用该槽位")


class SamplingParamsSchema(BaseModel):
    """酒馆预设 LLM 采样参数配置。"""

    model_config = ConfigDict(extra="allow")

    temperature: float | None = Field(default=None, ge=0.0, le=2.0, description="采样温度")
    top_p: float | None = Field(default=None, ge=0.0, le=1.0, description="核采样阈值")
    top_k: int | None = Field(default=None, ge=1, le=200, description="Top-K 候选截断")
    max_tokens: int | None = Field(default=None, ge=16, le=32768, description="单次最大生成 Token")
    presence_penalty: float | None = Field(default=None, ge=-2.0, le=2.0, description="存在惩罚")
    frequency_penalty: float | None = Field(default=None, ge=-2.0, le=2.0, description="频率惩罚")
    stop: list[str] | None = Field(default=None, max_length=16, description="停止词序列")


class RegexScriptSchema(BaseModel):
    """受控安全正则脚本条目 (模式长度严格限制 <= 1000 字符)。"""

    model_config = ConfigDict(extra="allow")

    id: str = Field(default="", max_length=64, description="脚本标识")
    name: str = Field(default="", max_length=120, description="脚本名称")
    pattern: str = Field(..., min_length=1, max_length=1000, description="正则表达式模式")
    replacement: str = Field(default="", max_length=4000, description="替换模板字符串")
    flags: str = Field(default="", max_length=16, description="正则标志位 (仅支持 i / m / s / u)")
    stage: RegexStage = Field(default="output", description="生效阶段 (input / output / both)")
    enabled: bool = Field(default=True, description="脚本是否启用")

    @field_validator("flags", mode="before")
    @classmethod
    def validate_flags(cls, value: object) -> str:
        """校验正则标志仅包含安全允许字符。"""
        if value is None:
            return ""
        if not isinstance(value, str):
            msg = "flags 必须为字符串"
            raise ValueError(msg)
        cleaned = value.strip().lower()
        invalid = [ch for ch in cleaned if ch not in _ALLOWED_REGEX_FLAGS]
        if invalid:
            msg = f"不支持的正则标志位: {''.join(sorted(set(invalid)))}"
            raise ValueError(msg)
        return "".join(dict.fromkeys(cleaned))


class FormattingConfigSchema(BaseModel):
    """酒馆宏变量与包裹格式配置。"""

    model_config = ConfigDict(extra="allow")

    wi_format: str = Field(default="{0}", max_length=256, description="世界书包裹格式")
    scenario_format: str = Field(default="{{scenario}}", max_length=256, description="场景包裹格式")
    personality_format: str = Field(
        default="{{personality}}",
        max_length=256,
        description="性格包裹格式",
    )
    trim_spaces: bool = Field(default=True, description="是否清理多余首尾空白")


class TavernPresetData(BaseModel):
    """酒馆预设强类型响应快照。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(..., description="预设唯一 ID")
    scope: TavernPresetScope = Field(..., description="预设作用域 (system / user)")
    owner_user_id: uuid.UUID | None = Field(default=None, description="归属用户 ID")
    name: str = Field(..., description="预设名称")
    description: str = Field(default="", description="预设描述说明")
    is_default: bool = Field(default=False, description="是否为当前作用域默认预设")
    is_active: bool = Field(default=True, description="预设是否启用")
    prompts_json: list[PromptSlotSchema] = Field(
        default_factory=list,
        description="模块化提示词槽位定义数组",
    )
    prompt_order_json: list[PromptOrderItemSchema] = Field(
        default_factory=list,
        description="提示词槽位编排顺序数组",
    )
    sampling_params_json: SamplingParamsSchema = Field(
        default_factory=SamplingParamsSchema,
        description="LLM 采样参数配置",
    )
    regex_scripts_json: list[RegexScriptSchema] = Field(
        default_factory=list,
        description="受控安全正则脚本数组",
    )
    formatting_json: FormattingConfigSchema = Field(
        default_factory=FormattingConfigSchema,
        description="宏与格式包裹配置",
    )
    version: int = Field(..., ge=1, description="单调递增版本号")
    created_at: datetime = Field(..., description="创建时间 (UTC)")
    updated_at: datetime = Field(..., description="更新时间 (UTC)")


class TavernPresetListData(BaseModel):
    """酒馆预设列表响应体。"""

    items: list[TavernPresetData] = Field(default_factory=list, description="可见预设列表")
    total: int = Field(default=0, ge=0, description="预设总数")


class TavernPresetCreateRequest(BaseModel):
    """创建用户自定义酒馆预设请求体。"""

    name: str = Field(..., min_length=1, max_length=120, description="预设名称")
    description: str = Field(default="", max_length=2000, description="预设风格说明")
    is_default: bool = Field(default=False, description="是否设为本人默认预设")
    prompts_json: list[PromptSlotSchema] = Field(
        default_factory=list,
        max_length=128,
        description="模块化提示词槽位定义数组",
    )
    prompt_order_json: list[PromptOrderItemSchema] = Field(
        default_factory=list,
        max_length=128,
        description="提示词槽位编排顺序数组",
    )
    sampling_params_json: SamplingParamsSchema = Field(
        default_factory=SamplingParamsSchema,
        description="LLM 采样参数配置",
    )
    regex_scripts_json: list[RegexScriptSchema] = Field(
        default_factory=list,
        max_length=64,
        description="受控安全正则脚本数组",
    )
    formatting_json: FormattingConfigSchema = Field(
        default_factory=FormattingConfigSchema,
        description="宏与格式包裹配置",
    )

    @field_validator("name", "description", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        """清除首尾空白字符。"""
        if isinstance(value, str):
            return value.strip()
        return value


class TavernPresetUpdateRequest(BaseModel):
    """更新用户自定义酒馆预设请求体 (仅更新非空字段, 每次成功更新递增 version)。"""

    name: str | None = Field(default=None, min_length=1, max_length=120, description="预设名称")
    description: str | None = Field(default=None, max_length=2000, description="预设风格说明")
    is_default: bool | None = Field(default=None, description="是否设为本人默认预设")
    is_active: bool | None = Field(default=None, description="是否启用该预设")
    prompts_json: list[PromptSlotSchema] | None = Field(
        default=None,
        max_length=128,
        description="模块化提示词槽位定义数组",
    )
    prompt_order_json: list[PromptOrderItemSchema] | None = Field(
        default=None,
        max_length=128,
        description="提示词槽位编排顺序数组",
    )
    sampling_params_json: SamplingParamsSchema | None = Field(
        default=None,
        description="LLM 采样参数配置",
    )
    regex_scripts_json: list[RegexScriptSchema] | None = Field(
        default=None,
        max_length=64,
        description="受控安全正则脚本数组",
    )
    formatting_json: FormattingConfigSchema | None = Field(
        default=None,
        description="宏与格式包裹配置",
    )

    @field_validator("name", "description", mode="before")
    @classmethod
    def strip_optional_text(cls, value: object) -> object:
        """清除非空字符串首尾空白。"""
        if isinstance(value, str):
            return value.strip()
        return value


class TavernPresetDeleteData(BaseModel):
    """删除用户自定义酒馆预设响应载荷。"""

    deleted_id: uuid.UUID = Field(..., description="已删除预设 ID")
    deleted: bool = Field(default=True, description="删除状态标识")


class RegexTestRequest(BaseModel):
    """受控安全正则测试请求体。"""

    pattern: str = Field(..., min_length=1, max_length=1000, description="待测正则表达式")
    replacement: str = Field(default="", max_length=4000, description="替换模板字符串")
    sample_text: str = Field(..., max_length=20000, description="测试样本文本")
    flags: str = Field(default="", max_length=16, description="正则标志位 (仅支持 i / m / s / u)")

    @field_validator("flags", mode="before")
    @classmethod
    def validate_test_flags(cls, value: object) -> str:
        """校验测试正则标志位合法性。"""
        if value is None:
            return ""
        if not isinstance(value, str):
            msg = "flags 必须为字符串"
            raise ValueError(msg)
        cleaned = value.strip().lower()
        invalid = [ch for ch in cleaned if ch not in _ALLOWED_REGEX_FLAGS]
        if invalid:
            msg = f"不支持的正则标志位: {''.join(sorted(set(invalid)))}"
            raise ValueError(msg)
        return "".join(dict.fromkeys(cleaned))


class RegexTestResult(BaseModel):
    """受控安全正则测试执行结果。"""

    matched: bool = Field(..., description="样本中是否存在至少一处匹配")
    match_count: int = Field(..., ge=0, description="累计匹配次数")
    matches: list[str] = Field(default_factory=list, description="匹配命中的子串预览 (最多 50 项)")
    output_text: str = Field(..., description="执行替换后的输出文本 (超时或错误时返回原文本)")
    timed_out: bool = Field(default=False, description="是否触发防 ReDoS 超时熔断")
    error: str | None = Field(default=None, description="语法或执行错误提示")
    elapsed_ms: float = Field(..., ge=0.0, description="正则实际执行耗时 (毫秒)")


__all__ = [
    "FormattingConfigSchema",
    "PromptOrderItemSchema",
    "PromptRole",
    "PromptSlotSchema",
    "RegexScriptSchema",
    "RegexStage",
    "RegexTestRequest",
    "RegexTestResult",
    "SamplingParamsSchema",
    "TavernPresetCreateRequest",
    "TavernPresetData",
    "TavernPresetDeleteData",
    "TavernPresetListData",
    "TavernPresetScope",
    "TavernPresetUpdateRequest",
]
