"""单轨世界书、词条、SillyTavern JSON 导入导出与混合召回强类型 Schema。

Usage:
    from app.schemas.world_book import (
        WorldBookCreateRequest,
        WorldBookDetailData,
        WorldBookHit,
        WorldBookRecallResult,
    )
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SelectiveLogic = Literal["and_any", "and_all", "not_any", "not_all"]
EntryPosition = Literal["before_char", "after_char", "before_an", "after_an", "at_depth"]
WorldBookScope = Literal["mine", "public", "character"]
RecallSource = Literal["constant", "keyword", "semantic"]


def normalize_keyword_list(raw: object) -> list[str]:
    """规整关键词数组: 接受字符串列表或逗号分隔串, 去空白并保序去重。"""
    items: list[str] = []
    if isinstance(raw, str):
        candidates = raw.split(",")
    elif isinstance(raw, (list, tuple)):
        candidates = [str(item) for item in raw]
    else:
        return []

    seen: set[str] = set()
    for part in candidates:
        cleaned = part.strip()
        if not cleaned:
            continue
        folded = cleaned.casefold()
        if folded in seen:
            continue
        seen.add(folded)
        items.append(cleaned)
    return items[:64]


class WorldBookHit(BaseModel):
    """世界书混合召回命中的单条词条快照。"""

    entry_id: uuid.UUID = Field(..., description="命中的词条 ID")
    world_book_id: uuid.UUID = Field(..., description="所属世界书 ID")
    title: str = Field(default="", description="词条名称 / 备注标题")
    content: str = Field(..., description="注入提示词的词条正文")
    position: str = Field(default="before_char", description="提示词注入锚点位置")
    depth: int = Field(default=4, ge=0, le=50, description="at_depth 锚点对话深度")
    insertion_order: int = Field(default=100, description="同优先级下的升序插入顺序")
    source: RecallSource = Field(..., description="命中来源 (constant / keyword / semantic)")
    score: float = Field(..., ge=0.0, le=1.0, description="相关度或命中置信分")
    token_count: int = Field(..., ge=0, description="词条估算 Token 占用量")


class WorldBookRecallResult(BaseModel):
    """世界书四步混合召回结果与降级观测元信息。"""

    hits: list[WorldBookHit] = Field(
        default_factory=list,
        description="按优先级与预算筛选后的命中列表",
    )
    hit_worldbook_ids: list[str] = Field(
        default_factory=list,
        description="实际产出命中的世界书 ID 字符串列表",
    )
    hit_entry_ids: list[str] = Field(
        default_factory=list,
        description="实际产出命中的词条 ID 字符串列表",
    )
    truncated_count: int = Field(default=0, ge=0, description="因超出 Token 预算被截断的候选数")
    degraded_semantic: bool = Field(
        default=False,
        description="本次召回是否触发了 pgvector 语义通道平滑降级",
    )
    degrade_reason: str = Field(
        default="",
        description="语义降级原因代码 (未降级时为空串)",
    )


class WorldBookEntryData(BaseModel):
    """世界书单条词条详情响应模型。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(..., description="词条唯一 ID")
    world_book_id: uuid.UUID = Field(..., description="所属世界书 ID")
    title: str = Field(default="", description="词条标题 / 备注")
    keys: list[str] = Field(default_factory=list, description="主触发关键词列表")
    secondary_keys: list[str] = Field(default_factory=list, description="次级过滤关键词列表")
    selective: bool = Field(default=False, description="是否启用次级关键词逻辑校验")
    selective_logic: SelectiveLogic = Field(default="and_any", description="次级关键词匹配逻辑")
    content: str = Field(..., description="词条正文内容")
    content_digest: str = Field(default="", description="正文 SHA-256 摘要")
    constant: bool = Field(default=False, description="是否无条件常驻注入")
    enabled: bool = Field(default=True, description="是否启用该词条")
    insertion_order: int = Field(default=100, description="同优先级下的升序插入顺序")
    position: EntryPosition = Field(default="before_char", description="提示词注入锚点位置")
    depth: int = Field(default=4, ge=0, le=50, description="at_depth 锚点对话深度")
    token_count: int = Field(default=0, ge=0, description="估算 Token 占用量")
    has_embedding: bool = Field(default=False, description="是否已写入 1536 维语义向量")
    created_at: datetime = Field(..., description="创建时间 (UTC)")
    updated_at: datetime = Field(..., description="更新时间 (UTC)")


class WorldBookSummaryData(BaseModel):
    """世界书列表摘要响应模型。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(..., description="世界书唯一 ID")
    owner_user_id: uuid.UUID = Field(..., description="所有者用户 ID")
    character_id: uuid.UUID | None = Field(default=None, description="绑定的角色卡 ID")
    name: str = Field(..., description="世界书名称")
    description: str = Field(default="", description="世界书用途与设定说明")
    is_public: bool = Field(default=False, description="是否公开给其他会话或角色复用")
    scan_depth: int = Field(default=6, ge=1, le=50, description="关键词扫描回顾消息轮次数")
    token_budget: int = Field(default=2048, ge=128, le=32768, description="单轮召回注入 Token 上限")
    recursive_scan: bool = Field(default=False, description="是否允许命中条目触发递归扫描")
    max_recursion_depth: int = Field(default=2, ge=0, le=3, description="最大递归扫描层数 (0-3)")
    version: int = Field(default=1, ge=1, description="单调递增版本号")
    entry_count: int = Field(default=0, ge=0, description="词条总数")
    created_at: datetime = Field(..., description="创建时间 (UTC)")
    updated_at: datetime = Field(..., description="更新时间 (UTC)")


class WorldBookDetailData(WorldBookSummaryData):
    """世界书详情响应模型 (包含按插入顺序排列的词条列表)。"""

    entries: list[WorldBookEntryData] = Field(default_factory=list, description="词条列表")


class WorldBookCreateRequest(BaseModel):
    """创建世界书请求体。"""

    name: str = Field(..., min_length=1, max_length=120, description="世界书名称 (1-120 字符)")
    description: str = Field(default="", max_length=4000, description="世界书说明")
    character_id: uuid.UUID | None = Field(default=None, description="可选绑定的本人角色卡 ID")
    is_public: bool = Field(default=False, description="是否公开")
    scan_depth: int = Field(default=6, ge=1, le=50, description="关键词扫描深度 (1-50)")
    token_budget: int = Field(default=2048, ge=128, le=32768, description="Token 预算上限")
    recursive_scan: bool = Field(default=False, description="是否开启递归扫描")
    max_recursion_depth: int = Field(default=2, ge=0, le=3, description="最大递归层数 (0-3)")

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        """去除名称首尾空白并拒绝全空白名称。"""
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                msg = "世界书名称不能为空白字符"
                raise ValueError(msg)
            return cleaned
        return value

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value: object) -> object:
        """去除说明首尾空白。"""
        return value.strip() if isinstance(value, str) else value


class WorldBookUpdateRequest(BaseModel):
    """更新世界书元数据请求体。"""

    name: str | None = Field(default=None, min_length=1, max_length=120, description="世界书名称")
    description: str | None = Field(default=None, max_length=4000, description="世界书说明")
    character_id: uuid.UUID | None = Field(default=None, description="绑定的本人角色卡 ID")
    is_public: bool | None = Field(default=None, description="是否公开")
    scan_depth: int | None = Field(default=None, ge=1, le=50, description="关键词扫描深度")
    token_budget: int | None = Field(default=None, ge=128, le=32768, description="Token 预算")
    recursive_scan: bool | None = Field(default=None, description="是否开启递归扫描")
    max_recursion_depth: int | None = Field(default=None, ge=0, le=3, description="最大递归层数")

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        """去除名称首尾空白并拒绝全空白名称。"""
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                msg = "世界书名称不能为空白字符"
                raise ValueError(msg)
            return cleaned
        return value

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value: object) -> object:
        """去除说明首尾空白。"""
        return value.strip() if isinstance(value, str) else value


class WorldBookEntryCreateRequest(BaseModel):
    """新增世界书词条请求体。"""

    title: str = Field(default="", max_length=160, description="词条名称 / 备注")
    keys: list[str] = Field(default_factory=list, max_length=64, description="主触发关键词列表")
    secondary_keys: list[str] = Field(
        default_factory=list,
        max_length=64,
        description="次级过滤关键词列表",
    )
    selective: bool = Field(default=False, description="是否启用次级关键词逻辑校验")
    selective_logic: SelectiveLogic = Field(default="and_any", description="次级关键词逻辑")
    content: str = Field(..., min_length=1, max_length=65536, description="词条正文")
    constant: bool = Field(default=False, description="是否常驻注入")
    enabled: bool = Field(default=True, description="是否启用")
    insertion_order: int = Field(default=100, ge=-100000, le=100000, description="升序插入顺序")
    position: EntryPosition = Field(default="before_char", description="提示词注入位置")
    depth: int = Field(default=4, ge=0, le=50, description="at_depth 锚点对话深度")

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value: object) -> object:
        """去除标题首尾空白。"""
        return value.strip() if isinstance(value, str) else value

    @field_validator("keys", "secondary_keys", mode="before")
    @classmethod
    def normalize_keys(cls, value: object) -> list[str]:
        """规整主/次触发关键词列表。"""
        return normalize_keyword_list(value)


class WorldBookEntryUpdateRequest(BaseModel):
    """更新世界书词条请求体。"""

    title: str | None = Field(default=None, max_length=160, description="词条名称 / 备注")
    keys: list[str] | None = Field(default=None, max_length=64, description="主触发关键词列表")
    secondary_keys: list[str] | None = Field(
        default=None,
        max_length=64,
        description="次级过滤关键词列表",
    )
    selective: bool | None = Field(default=None, description="是否启用次级关键词逻辑校验")
    selective_logic: SelectiveLogic | None = Field(default=None, description="次级关键词逻辑")
    content: str | None = Field(default=None, min_length=1, max_length=65536, description="正文")
    constant: bool | None = Field(default=None, description="是否常驻注入")
    enabled: bool | None = Field(default=None, description="是否启用")
    insertion_order: int | None = Field(
        default=None,
        ge=-100000,
        le=100000,
        description="升序插入顺序",
    )
    position: EntryPosition | None = Field(default=None, description="提示词注入位置")
    depth: int | None = Field(default=None, ge=0, le=50, description="at_depth 锚点对话深度")

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value: object) -> object:
        """去除标题首尾空白。"""
        return value.strip() if isinstance(value, str) else value

    @field_validator("keys", "secondary_keys", mode="before")
    @classmethod
    def normalize_keys(cls, value: object) -> list[str] | None:
        """规整主/次触发关键词列表。"""
        if value is None:
            return None
        return normalize_keyword_list(value)


class WorldBookDeleteData(BaseModel):
    """删除世界书或词条响应模型。"""

    deleted_id: uuid.UUID = Field(..., description="已删除的资源 ID")
    world_book_version: int | None = Field(
        default=None,
        ge=1,
        description="词条变更后所属世界书的最新版本号",
    )


class WorldBookImportRequest(BaseModel):
    """导入标准 SillyTavern WorldBook JSON 请求体 (兼容字典型与数组型 entries)。"""

    model_config = ConfigDict(extra="ignore")

    name: str | None = Field(default=None, max_length=120, description="世界书名称 (可覆盖原名)")
    description: str = Field(default="", max_length=4000, description="世界书说明")
    character_id: uuid.UUID | None = Field(default=None, description="可选绑定的本人角色卡 ID")
    is_public: bool = Field(default=False, description="是否公开")
    scan_depth: int | None = Field(default=None, ge=1, le=50, description="关键词扫描深度")
    token_budget: int | None = Field(default=None, ge=128, le=32768, description="Token 预算")
    recursive_scan: bool | None = Field(default=None, description="是否开启递归扫描")
    recursive_scanning: bool | None = Field(
        default=None,
        description="SillyTavern 兼容字段: 是否开启递归扫描",
    )
    max_recursion_depth: int | None = Field(default=None, ge=0, le=3, description="最大递归层数")
    entries: list[dict[str, Any]] | dict[str, dict[str, Any]] = Field(
        default_factory=list,
        description="词条集合 (兼容 ST 字典型 {'0': {...}} 与数组型 [{...}])",
    )


class WorldBookExportEntryData(BaseModel):
    """标准 SillyTavern WorldBook 导出词条结构。"""

    uid: int = Field(..., ge=0, description="词条顺序编号")
    id: int = Field(..., ge=0, description="SillyTavern 兼容词条编号")
    comment: str = Field(default="", description="SillyTavern 词条备注标题")
    name: str = Field(default="", description="词条名称")
    key: list[str] = Field(default_factory=list, description="SillyTavern 主触发关键词")
    keys: list[str] = Field(default_factory=list, description="V2/V3 兼容主触发关键词")
    keysecondary: list[str] = Field(default_factory=list, description="SillyTavern 次级关键词")
    secondary_keys: list[str] = Field(default_factory=list, description="V2/V3 兼容次级关键词")
    selective: bool = Field(default=False, description="是否启用次级关键词逻辑")
    selective_logic: SelectiveLogic = Field(default="and_any", description="次级逻辑字符串标识")
    selectiveLogic: int = Field(default=0, ge=0, le=3, description="SillyTavern 次级逻辑数值码")
    content: str = Field(default="", description="词条正文内容")
    constant: bool = Field(default=False, description="是否常驻注入")
    enabled: bool = Field(default=True, description="是否启用")
    disable: bool = Field(default=False, description="SillyTavern 兼容禁用标记")
    order: int = Field(default=100, description="SillyTavern 插入顺序")
    insertion_order: int = Field(default=100, description="V2/V3 兼容插入顺序")
    position: EntryPosition = Field(default="before_char", description="注入锚点位置")
    depth: int = Field(default=4, ge=0, le=50, description="at_depth 锚点对话深度")


class WorldBookExportData(BaseModel):
    """标准 SillyTavern WorldBook JSON 导出响应模型。"""

    name: str = Field(..., description="世界书名称")
    description: str = Field(default="", description="世界书说明")
    scan_depth: int = Field(default=6, ge=1, le=50, description="关键词扫描深度")
    token_budget: int = Field(default=2048, ge=128, le=32768, description="Token 预算")
    recursive_scanning: bool = Field(default=False, description="是否开启递归扫描")
    max_recursion_depth: int = Field(default=2, ge=0, le=3, description="最大递归层数")
    extensions: dict[str, Any] = Field(default_factory=dict, description="扩展元数据")
    entries: dict[str, WorldBookExportEntryData] = Field(
        default_factory=dict,
        description="按字符串编号索引的标准 ST 词条字典",
    )


class WorldBookTestRecallRequest(BaseModel):
    """世界书召回调试请求体。"""

    recent_texts: list[str] = Field(
        default_factory=list,
        max_length=50,
        description="按时间从早到晚排列的样例对话文本列表",
    )
    query_text: str | None = Field(
        default=None,
        max_length=16000,
        description="可选单条调试文本 (若提供将追加至 recent_texts 末尾)",
    )
    query_embedding: list[float] | None = Field(
        default=None,
        description="可选 1536 维语义查询向量 (缺失时优雅降级为常驻+关键词)",
    )
    token_budget: int | None = Field(
        default=None,
        ge=128,
        le=32768,
        description="可选覆盖本次调试的 Token 预算上限",
    )
    character_id: uuid.UUID | None = Field(
        default=None,
        description="可选模拟对话角色 ID",
    )


__all__ = [
    "EntryPosition",
    "RecallSource",
    "SelectiveLogic",
    "WorldBookCreateRequest",
    "WorldBookDeleteData",
    "WorldBookDetailData",
    "WorldBookEntryCreateRequest",
    "WorldBookEntryData",
    "WorldBookEntryUpdateRequest",
    "WorldBookExportData",
    "WorldBookExportEntryData",
    "WorldBookHit",
    "WorldBookImportRequest",
    "WorldBookRecallResult",
    "WorldBookScope",
    "WorldBookSummaryData",
    "WorldBookTestRecallRequest",
    "WorldBookUpdateRequest",
    "normalize_keyword_list",
]
