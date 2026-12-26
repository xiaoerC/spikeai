"""管理后台内容治理 (角色审核、对话审计、系统酒馆预设与世界书监管) Pydantic v2 模型。

强类型具名化出参与入参校验, 与运营基础 Schema 物理拆分解耦。

Usage:
    from app.schemas.admin_content import AdminCharacterItemOut, AdminChatTranscriptOut
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.admin_ops import CurrencyType, TrimmedStr

type CharacterStatus = Literal["draft", "published", "private", "banned", "deleted"]


# ---------------------------------------------------------------------------
# 一、角色卡审核治理
# ---------------------------------------------------------------------------


class AdminCharacterMetricsOut(BaseModel):
    """角色卡聚合热度指标快照。"""

    model_config = ConfigDict(from_attributes=True)

    view_count: int = Field(default=0, ge=0, description="详情浏览数")
    chat_count: int = Field(default=0, ge=0, description="累计会话数")
    message_count: int = Field(default=0, ge=0, description="累计消息轮次")
    like_count: int = Field(default=0, ge=0, description="点赞数")
    favorite_count: int = Field(default=0, ge=0, description="收藏数")
    comment_count: int = Field(default=0, ge=0, description="有效评论数")
    rating_count: int = Field(default=0, ge=0, description="评分人数")
    rating_sum: int = Field(default=0, ge=0, description="评分总分")
    tip_total_coins: int = Field(default=0, ge=0, description="累计获赏星元")
    hot_score: float = Field(default=0.0, description="综合热度分")


class AdminCharacterItemOut(BaseModel):
    """角色卡列表分页条目输出。"""

    id: uuid.UUID = Field(description="角色卡 ID")
    creator_id: uuid.UUID = Field(description="创作者用户 ID")
    creator_email: str | None = Field(default=None, description="创作者邮箱")
    creator_username: str | None = Field(default=None, description="创作者昵称")
    name: str = Field(description="角色名称")
    tagline: str = Field(default="", description="一句话简介")
    category: str = Field(description="题材分类")
    avatar_url: str = Field(default="", description="封面头像路径")
    tags: list[str] = Field(default_factory=list, description="标签列表")
    spec_version: Literal["v2", "v3"] = Field(description="兼容规范版本")
    is_nsfw: bool = Field(description="是否敏感分级")
    status: CharacterStatus = Field(description="审核发布状态")
    review_note: str = Field(default="", description="审核说明")
    published_at: datetime | None = Field(default=None, description="首次上架时间 (UTC)")
    chat_count: int = Field(default=0, ge=0, description="累计会话数")
    message_count: int = Field(default=0, ge=0, description="累计消息轮次")
    like_count: int = Field(default=0, ge=0, description="点赞数")
    favorite_count: int = Field(default=0, ge=0, description="收藏数")
    hot_score: float = Field(default=0.0, description="热度分")
    created_at: datetime = Field(description="创建时间 (UTC)")
    updated_at: datetime = Field(description="更新时间 (UTC)")


class AdminCharacterDetailOut(AdminCharacterItemOut):
    """角色卡完整审核详情输出。"""

    banner_url: str = Field(default="", description="详情横幅路径")
    description: str = Field(default="", description="角色人设描述")
    personality: str = Field(default="", description="性格摘要")
    scenario: str = Field(default="", description="场景与世界观")
    first_message: str = Field(default="", description="首条开场白")
    alternate_greetings: list[str] = Field(default_factory=list, description="备用开场白列表")
    example_dialogues: str = Field(default="", description="示例对话")
    system_prompt: str = Field(default="", description="角色系统提示词")
    post_history_instructions: str = Field(default="", description="上下文尾部追加指令")
    creator_notes: str = Field(default="", description="创作者备注")
    prologue_html: str = Field(default="", description="序言 HTML (渲染端必须先净化)")
    character_version: str = Field(default="1.0.0", description="角色卡版本号")
    source_card_sha256: str = Field(default="", description="导入卡摘要")
    metrics: AdminCharacterMetricsOut = Field(
        default_factory=AdminCharacterMetricsOut, description="角色聚合统计指标"
    )


class AdminCharacterReviewRequest(BaseModel):
    """运营角色卡审核动作请求。"""

    action: Literal["approve", "ban", "restore_draft"] = Field(
        description="审核动作 (approve 上架 / ban 下架封禁 / restore_draft 退回草稿)"
    )
    review_note: TrimmedStr = Field(min_length=1, max_length=500, description="必填审核结论说明")


class AdminCharacterReviewOut(BaseModel):
    """角色卡审核结果输出。"""

    id: uuid.UUID = Field(description="角色卡 ID")
    name: str = Field(description="角色名称")
    previous_status: CharacterStatus = Field(description="审核前状态")
    status: CharacterStatus = Field(description="审核后状态")
    review_note: str = Field(description="审核结论说明")
    published_at: datetime | None = Field(default=None, description="公开上架时间 (UTC)")
    updated_at: datetime = Field(description="更新时间 (UTC)")


# ---------------------------------------------------------------------------
# 二、对话与分支只读审计
# ---------------------------------------------------------------------------


class AdminChatSessionItemOut(BaseModel):
    """全站对话会话分页条目输出。"""

    id: uuid.UUID = Field(description="会话 ID")
    user_id: uuid.UUID = Field(description="所属用户 ID")
    user_email: str | None = Field(default=None, description="所属用户邮箱")
    username: str | None = Field(default=None, description="所属用户昵称")
    character_id: uuid.UUID = Field(description="角色卡 ID")
    character_name: str | None = Field(default=None, description="角色卡名称")
    title: str = Field(default="", description="会话标题")
    active_branch_id: uuid.UUID | None = Field(default=None, description="当前活跃分支 ID")
    model_id: uuid.UUID | None = Field(default=None, description="选用模型 ID")
    preset_id: uuid.UUID | None = Field(default=None, description="选用预设 ID")
    branch_count: int = Field(default=0, ge=0, description="剧情分支总数")
    message_count: int = Field(default=0, ge=0, description="有效消息总数")
    is_pinned: bool = Field(description="是否置顶")
    is_archived: bool = Field(description="是否已归档")
    last_message_at: datetime | None = Field(default=None, description="最近消息时间 (UTC)")
    created_at: datetime = Field(description="创建时间 (UTC)")
    updated_at: datetime = Field(description="更新时间 (UTC)")


class AdminStoryBranchOut(BaseModel):
    """会话剧情分支摘要输出。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(description="分支 ID")
    session_id: uuid.UUID = Field(description="所属会话 ID")
    name: str = Field(description="分支名称")
    parent_branch_id: uuid.UUID | None = Field(default=None, description="父分支 ID")
    fork_message_id: uuid.UUID | None = Field(default=None, description="分叉起点消息 ID")
    head_message_id: uuid.UUID | None = Field(default=None, description="分支叶节点消息 ID")
    is_default: bool = Field(description="是否主线默认分支")
    status: Literal["active", "archived"] = Field(description="分支状态")
    message_count: int = Field(default=0, ge=0, description="归属该分支的直属消息数")
    created_at: datetime = Field(description="分支创建时间 (UTC)")


class AdminChatMessageOut(BaseModel):
    """只读审计对话消息条目输出 (含上下文追踪与计费元数据)。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(description="消息 ID")
    session_id: uuid.UUID = Field(description="所属会话 ID")
    branch_id: uuid.UUID = Field(description="创建所属分支 ID")
    parent_message_id: uuid.UUID | None = Field(default=None, description="父消息节点 ID")
    role: Literal["system", "user", "assistant"] = Field(description="消息角色")
    content: str = Field(default="", description="消息正文")
    thinking_content: str = Field(default="", description="思考链正文")
    status: Literal["streaming", "completed", "aborted", "failed"] = Field(description="生成状态")
    finish_reason: str = Field(default="", description="上游终止原因")
    model_key: str = Field(default="", description="生成模型标识快照")
    input_tokens: int = Field(default=0, ge=0, description="输入 Token 消耗")
    output_tokens: int = Field(default=0, ge=0, description="输出 Token 消耗")
    charged_currency: CurrencyType = Field(default="star", description="结算币种")
    charged_amount: int = Field(default=0, ge=0, description="实际扣费额度")
    run_id: str = Field(default="", description="单次执行追踪 ID")
    context_trace_json: dict[str, Any] = Field(
        default_factory=dict, description="命中世界书、激活 Mod 与管线预算追踪数据"
    )
    created_at: datetime = Field(description="创建时间 (UTC)")
    updated_at: datetime = Field(description="更新时间 (UTC)")


class AdminChatTranscriptOut(BaseModel):
    """分支感知会话完整只读对话记录响应。"""

    session_id: uuid.UUID = Field(description="会话 ID")
    user_id: uuid.UUID = Field(description="所属用户 ID")
    user_email: str | None = Field(default=None, description="所属用户邮箱")
    username: str | None = Field(default=None, description="所属用户昵称")
    character_id: uuid.UUID = Field(description="角色卡 ID")
    character_name: str | None = Field(default=None, description="角色卡名称")
    title: str = Field(default="", description="会话标题")
    active_branch_id: uuid.UUID | None = Field(default=None, description="会话当前活跃分支 ID")
    selected_branch_id: uuid.UUID | None = Field(default=None, description="本次查询命中的分支 ID")
    is_archived: bool = Field(description="会话是否已归档")
    branches: list[AdminStoryBranchOut] = Field(default_factory=list, description="全部分支列表")
    messages: list[AdminChatMessageOut] = Field(
        default_factory=list, description="按 DAG 根节点至当前分支叶节点有序展开的消息列表"
    )
    total_input_tokens: int = Field(default=0, ge=0, description="当前分支累计输入 Token")
    total_output_tokens: int = Field(default=0, ge=0, description="当前分支累计输出 Token")
    total_charged_star: int = Field(default=0, ge=0, description="当前分支累计实扣星元")
    total_charged_moon: int = Field(default=0, ge=0, description="当前分支累计实扣月华")


# ---------------------------------------------------------------------------
# 三、系统酒馆预设、防 ReDoS 正则沙箱与世界书治理
# ---------------------------------------------------------------------------


class AdminTavernPresetOut(BaseModel):
    """系统级酒馆预设输出。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(description="预设 ID")
    scope: Literal["system", "user"] = Field(description="预设作用域")
    name: str = Field(description="预设名称")
    description: str = Field(default="", description="预设用途说明")
    is_default: bool = Field(description="是否为系统默认预设")
    is_active: bool = Field(description="预设是否启用")
    prompts_json: list[dict[str, Any]] = Field(default_factory=list, description="提示词槽位定义")
    prompt_order_json: list[dict[str, Any]] = Field(default_factory=list, description="槽位排序")
    sampling_params_json: dict[str, Any] = Field(default_factory=dict, description="采样参数")
    regex_scripts_json: list[dict[str, Any]] = Field(default_factory=list, description="正则规则")
    formatting_json: dict[str, Any] = Field(default_factory=dict, description="格式化配置")
    version: int = Field(ge=1, description="单调递增版本号")
    created_at: datetime = Field(description="创建时间 (UTC)")
    updated_at: datetime = Field(description="更新时间 (UTC)")


class AdminTavernPresetCreateRequest(BaseModel):
    """创建系统级酒馆预设请求。"""

    name: TrimmedStr = Field(min_length=1, max_length=120, description="预设名称")
    description: str = Field(default="", max_length=2000, description="预设说明")
    is_default: bool = Field(default=False, description="是否设为系统默认预设")
    is_active: bool = Field(default=True, description="是否启用")
    prompts_json: list[dict[str, Any]] = Field(default_factory=list, description="提示词槽位数组")
    prompt_order_json: list[dict[str, Any]] = Field(default_factory=list, description="槽位顺序")
    sampling_params_json: dict[str, Any] = Field(default_factory=dict, description="采样参数")
    regex_scripts_json: list[dict[str, Any]] = Field(default_factory=list, description="正则脚本")
    formatting_json: dict[str, Any] = Field(default_factory=dict, description="包裹格式配置")


class AdminTavernPresetUpdateRequest(BaseModel):
    """更新系统级酒馆预设请求 (保存时自动递增 version)。"""

    name: TrimmedStr | None = Field(
        default=None, min_length=1, max_length=120, description="预设名称"
    )
    description: str | None = Field(default=None, max_length=2000, description="预设说明")
    is_default: bool | None = Field(default=None, description="是否设为系统默认预设")
    is_active: bool | None = Field(default=None, description="是否启用")
    prompts_json: list[dict[str, Any]] | None = Field(default=None, description="提示词槽位数组")
    prompt_order_json: list[dict[str, Any]] | None = Field(default=None, description="槽位顺序")
    sampling_params_json: dict[str, Any] | None = Field(default=None, description="采样参数")
    regex_scripts_json: list[dict[str, Any]] | None = Field(default=None, description="正则脚本")
    formatting_json: dict[str, Any] | None = Field(default=None, description="包裹格式配置")


class AdminRegexSandboxRequest(BaseModel):
    """防 ReDoS 正则安全测试沙箱请求 (强制 0.2s 超时阻断)。"""

    pattern: str = Field(min_length=1, max_length=2000, description="待测正则表达式")
    replacement: str = Field(default="", max_length=4000, description="替换模板文本")
    sample_text: str = Field(default="", max_length=50000, description="待匹配样本文本")
    flags: list[Literal["i", "m", "s"]] = Field(
        default_factory=list, description="可选正则标志位 (i / m / s)"
    )


class AdminRegexSandboxOut(BaseModel):
    """防 ReDoS 正则安全测试沙箱响应。"""

    matched_count: int = Field(ge=0, description="实际替换命中次数")
    output_text: str = Field(description="替换后的输出文本 (超时时原样返回输入文本)")
    timed_out: bool = Field(description="是否触发 0.2s 安全超时阻断")
    elapsed_ms: int = Field(ge=0, description="实际执行耗时 (毫秒)")
    detail: str = Field(description="执行状态说明")


class AdminWorldBookItemOut(BaseModel):
    """全站单轨世界书分页条目输出 (含词条与向量化统计)。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(description="世界书 ID")
    owner_user_id: uuid.UUID = Field(description="所有者用户 ID")
    owner_email: str | None = Field(default=None, description="所有者邮箱")
    owner_username: str | None = Field(default=None, description="所有者昵称")
    character_id: uuid.UUID | None = Field(default=None, description="绑定角色卡 ID")
    character_name: str | None = Field(default=None, description="绑定角色卡名称")
    name: str = Field(description="世界书名称")
    description: str = Field(default="", description="世界书说明")
    is_public: bool = Field(description="是否公开可见")
    scan_depth: int = Field(ge=1, description="扫描回顾轮次")
    token_budget: int = Field(ge=128, description="单轮注入 Token 上限")
    recursive_scan: bool = Field(description="是否开启递归扫描")
    max_recursion_depth: int = Field(ge=0, description="最大递归深度")
    version: int = Field(ge=1, description="自动机缓存版本号")
    entry_count: int = Field(default=0, ge=0, description="总词条数")
    enabled_entry_count: int = Field(default=0, ge=0, description="已启用词条数")
    embedded_entry_count: int = Field(default=0, ge=0, description="已完成向量化词条数")
    total_tokens: int = Field(default=0, ge=0, description="词条估算 Token 总量")
    created_at: datetime = Field(description="创建时间 (UTC)")
    updated_at: datetime = Field(description="更新时间 (UTC)")


class AdminWorldBookVisibilityRequest(BaseModel):
    """运营调整世界书公开合规状态请求。"""

    is_public: bool = Field(description="目标公开状态 (false 合规下架私有 / true 允许公开)")
    reason: TrimmedStr = Field(default="", max_length=500, description="合规操作说明")


class AdminWorldBookVisibilityOut(BaseModel):
    """世界书公开状态变更结果响应。"""

    id: uuid.UUID = Field(description="世界书 ID")
    name: str = Field(description="世界书名称")
    previous_is_public: bool = Field(description="变更前公开状态")
    is_public: bool = Field(description="变更后公开状态")
    version: int = Field(ge=1, description="递增后的自动机缓存版本号")
    updated_at: datetime = Field(description="更新时间 (UTC)")


__all__ = [
    "AdminCharacterDetailOut",
    "AdminCharacterItemOut",
    "AdminCharacterMetricsOut",
    "AdminCharacterReviewOut",
    "AdminCharacterReviewRequest",
    "AdminChatMessageOut",
    "AdminChatSessionItemOut",
    "AdminChatTranscriptOut",
    "AdminRegexSandboxOut",
    "AdminRegexSandboxRequest",
    "AdminStoryBranchOut",
    "AdminTavernPresetCreateRequest",
    "AdminTavernPresetOut",
    "AdminTavernPresetUpdateRequest",
    "AdminWorldBookItemOut",
    "AdminWorldBookVisibilityOut",
    "AdminWorldBookVisibilityRequest",
    "CharacterStatus",
]
