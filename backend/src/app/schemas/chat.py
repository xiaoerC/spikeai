"""对话会话、DAG 剧情分支树、6-Tab 叙事状态机与 38 变量主控台强类型 Schema。

全部 REST 响应载荷均为具名 Pydantic v2 模型, 确保 OpenAPI 契约与前端强类型一一对应;
6-Tab 叙事状态机仅承载纯语义数据, 严禁混入样式类或呈现层标记。

Usage:
    from app.schemas.chat import (
        ChatMessageData,
        ChatSessionDetailData,
        ChatStreamRequest,
        ControlPanelData,
        NarrativeStateData,
        StoryDagData,
    )
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

MessageRole = Literal["system", "user", "assistant"]
MessageStatus = Literal["streaming", "completed", "aborted", "failed"]
BranchStatus = Literal["active", "archived"]
CurrencyType = Literal["star", "moon"]
ReplacementScope = Literal["input", "output", "both"]
QuestStatus = Literal["active", "completed", "failed", "paused"]
ControlVariableValue = bool | int | float | str


class TimeLocationState(BaseModel):
    """Tab 1: 当前时空、天气与场景环境纯语义状态。"""

    era: str = Field(default="", max_length=120, description="时代或纪年描述")
    date_label: str = Field(default="", max_length=120, description="当前剧情日期标签")
    time_of_day: str = Field(default="", max_length=80, description="时段描述 (如深夜/黎明)")
    location: str = Field(default="", max_length=160, description="主场景地点")
    sub_location: str = Field(default="", max_length=160, description="子区域或房间")
    weather: str = Field(default="", max_length=80, description="天气状况")
    atmosphere: str = Field(default="", max_length=200, description="环境氛围摘要")


class ProtagonistState(BaseModel):
    """Tab 2: 主角/玩家角色纯语义状态、基础数值与 Buff 列表。"""

    name: str = Field(default="", max_length=80, description="主角称呼")
    title: str = Field(default="", max_length=120, description="身份或头衔")
    mood: str = Field(default="", max_length=80, description="当前情绪状态")
    health: int = Field(default=100, ge=0, le=100, description="健康度 (0-100)")
    energy: int = Field(default=100, ge=0, le=100, description="精力值 (0-100)")
    attributes: dict[str, int | float | str] = Field(
        default_factory=dict, description="扩展属性键值表"
    )
    buffs: list[str] = Field(default_factory=list, description="当前生效状态标签列表")
    status_summary: str = Field(default="", max_length=400, description="当前状态一句话摘要")


class RelationshipItem(BaseModel):
    """Tab 3: NPC 好感度、立场与羁绊关系条目。"""

    npc_id: str = Field(..., min_length=1, max_length=80, description="NPC 稳定标识")
    name: str = Field(..., min_length=1, max_length=120, description="NPC 姓名")
    affinity: int = Field(default=0, ge=-100, le=100, description="好感度 (-100 至 100)")
    stance: str = Field(default="neutral", max_length=40, description="当前立场标签")
    bond_label: str = Field(default="", max_length=80, description="羁绊关系描述")
    notes: str = Field(default="", max_length=400, description="近期互动备注")


class InventoryItem(BaseModel):
    """Tab 4: 背包道具、装备与关键线索条目。"""

    item_id: str = Field(..., min_length=1, max_length=80, description="物品稳定标识")
    name: str = Field(..., min_length=1, max_length=120, description="物品名称")
    category: str = Field(default="item", max_length=40, description="物品类别")
    quantity: int = Field(default=1, ge=0, description="持有数量")
    equipped: bool = Field(default=False, description="是否处于装备/随身激活态")
    description: str = Field(default="", max_length=400, description="物品用途或线索描述")


class QuestItem(BaseModel):
    """Tab 5: 剧情任务目标与推进进度条目。"""

    quest_id: str = Field(..., min_length=1, max_length=80, description="任务稳定标识")
    title: str = Field(..., min_length=1, max_length=160, description="任务标题")
    status: QuestStatus = Field(default="active", description="任务状态")
    progress: str = Field(default="", max_length=200, description="当前推进进展")
    summary: str = Field(default="", max_length=400, description="任务背景与目标说明")


class WorldEventItem(BaseModel):
    """Tab 6: 世界大事件与剧情里程碑条目。"""

    event_id: str = Field(..., min_length=1, max_length=80, description="事件稳定标识")
    title: str = Field(..., min_length=1, max_length=160, description="事件标题")
    turn_number: int = Field(default=0, ge=0, description="发生时的叙事回合数")
    impact: str = Field(default="", max_length=200, description="持续影响摘要")
    summary: str = Field(default="", max_length=400, description="事件经过摘要")


class NarrativeStateData(BaseModel):
    """会话级 6-Tab 结构化叙事状态机完整响应载荷。"""

    session_id: uuid.UUID = Field(..., description="关联会话 ID")
    branch_id: uuid.UUID | None = Field(default=None, description="最近同步的剧情分支 ID")
    turn_count: int = Field(default=0, ge=0, description="叙事推进总回合数")
    time_location: TimeLocationState = Field(default_factory=TimeLocationState)
    protagonist: ProtagonistState = Field(default_factory=ProtagonistState)
    relationships: list[RelationshipItem] = Field(default_factory=list)
    inventory: list[InventoryItem] = Field(default_factory=list)
    quests: list[QuestItem] = Field(default_factory=list)
    events: list[WorldEventItem] = Field(default_factory=list)
    version: int = Field(default=1, ge=1, description="乐观锁版本号")
    updated_at: datetime = Field(..., description="最近更新时间 (UTC)")


class NarrativeStateUpdateRequest(BaseModel):
    """人工编辑或覆写 6-Tab 叙事状态机请求体。"""

    branch_id: uuid.UUID | None = Field(default=None, description="目标剧情分支 ID")
    turn_count: int | None = Field(default=None, ge=0, description="可选覆写回合数")
    time_location: TimeLocationState | None = Field(default=None, description="Tab 1 覆写")
    protagonist: ProtagonistState | None = Field(default=None, description="Tab 2 覆写")
    relationships: list[RelationshipItem] | None = Field(default=None, description="Tab 3 覆写")
    inventory: list[InventoryItem] | None = Field(default=None, description="Tab 4 覆写")
    quests: list[QuestItem] | None = Field(default=None, description="Tab 5 覆写")
    events: list[WorldEventItem] | None = Field(default=None, description="Tab 6 覆写")
    expected_version: int | None = Field(default=None, ge=1, description="可选乐观锁期望版本号")


class MemoryBlockItem(BaseModel):
    """用户置顶长期记忆块定义。"""

    id: str = Field(default="", max_length=64, description="记忆块唯一标识")
    title: str = Field(default="", max_length=120, description="记忆块标题")
    content: str = Field(..., min_length=1, max_length=4000, description="记忆正文")
    enabled: bool = Field(default=True, description="是否参与本轮提示词注入")
    priority: int = Field(default=100, ge=0, le=1000, description="升序注入优先级")


class TextReplacementRule(BaseModel):
    """会话级输入/输出词表替换规则。"""

    pattern: str = Field(..., min_length=1, max_length=200, description="匹配模式或原文")
    replacement: str = Field(default="", max_length=500, description="替换目标文本")
    scope: ReplacementScope = Field(default="both", description="作用范围 (input/output/both)")
    is_regex: bool = Field(default=False, description="是否按受控正则表达式匹配")
    enabled: bool = Field(default=True, description="是否启用该规则")


class ControlPanelData(BaseModel):
    """会话级 38 变量主控台、玩家人设与记忆块配置响应载荷。"""

    session_id: uuid.UUID = Field(..., description="关联会话 ID")
    user_name: str = Field(..., description="当前剧情中玩家扮演称呼")
    user_persona: str = Field(default="", description="玩家人设与背景描述")
    custom_prompt: str = Field(default="", description="用户自定义系统指令补充")
    variables: dict[str, ControlVariableValue] = Field(
        default_factory=dict, description="完整合并后的 38 项主控参数键值对"
    )
    memory_blocks: list[MemoryBlockItem] = Field(default_factory=list)
    text_replacements: list[TextReplacementRule] = Field(default_factory=list)
    bgm_enabled: bool = Field(default=True, description="是否开启环境背景音偏好")
    tts_voice: str = Field(default="", description="默认 TTS 音色标识")
    version: int = Field(default=1, ge=1, description="乐观锁版本号")
    updated_at: datetime = Field(..., description="最近更新时间 (UTC)")


class ControlPanelUpdateRequest(BaseModel):
    """更新会话 38 变量主控台、玩家人设与记忆块请求体。"""

    user_name: str | None = Field(default=None, min_length=1, max_length=80)
    user_persona: str | None = Field(default=None, max_length=4000)
    custom_prompt: str | None = Field(default=None, max_length=8000)
    variables: dict[str, ControlVariableValue] | None = None
    memory_blocks: list[MemoryBlockItem] | None = None
    text_replacements: list[TextReplacementRule] | None = None
    bgm_enabled: bool | None = None
    tts_voice: str | None = Field(default=None, max_length=64)
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("user_name", "tts_voice", mode="before")
    @classmethod
    def strip_short_fields(cls, value: object) -> object:
        """规范化短文本字段首尾空白。"""
        return value.strip() if isinstance(value, str) else value


class CharacterBriefData(BaseModel):
    """会话列表与详情中内嵌的角色卡摘要。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    tagline: str = ""
    avatar_url: str = ""
    category: str = ""


class StoryBranchData(BaseModel):
    """DAG 剧情分支元数据载荷。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    name: str
    parent_branch_id: uuid.UUID | None = None
    fork_message_id: uuid.UUID | None = None
    head_message_id: uuid.UUID | None = None
    is_default: bool = False
    status: BranchStatus = "active"
    created_at: datetime
    updated_at: datetime


class CreateSessionRequest(BaseModel):
    """新建角色对话会话请求体。"""

    character_id: uuid.UUID = Field(..., description="目标角色卡 ID")
    title: str | None = Field(default=None, max_length=160, description="自定义会话标题")
    model_id: uuid.UUID | None = Field(default=None, description="初始选用的 LLM 模型 ID")
    preset_id: uuid.UUID | None = Field(default=None, description="初始选用的酒馆预设 ID")
    mounted_worldbook_ids: list[uuid.UUID] = Field(default_factory=list)
    greeting_index: int = Field(default=0, ge=-1, le=50, description="-1 跳过, 0 主开场白")
    user_name: str | None = Field(default=None, min_length=1, max_length=80)

    @field_validator("title", "user_name", mode="before")
    @classmethod
    def strip_optional_text(cls, value: object) -> object:
        """规范化可选标题与玩家称呼。"""
        return (value.strip() or None) if isinstance(value, str) else value


class UpdateSessionRequest(BaseModel):
    """更新会话标题、置顶、归档、模型、预设或世界书挂载请求体。"""

    title: str | None = Field(default=None, min_length=1, max_length=160)
    is_pinned: bool | None = None
    is_archived: bool | None = None
    model_id: uuid.UUID | None = None
    preset_id: uuid.UUID | None = None
    mounted_worldbook_ids: list[uuid.UUID] | None = None

    @field_validator("title", mode="before")
    @classmethod
    def strip_title(cls, value: object) -> object:
        """规范化标题首尾空白。"""
        return value.strip() if isinstance(value, str) else value


class ChatSessionSummaryData(BaseModel):
    """会话分页列表单条摘要载荷。"""

    id: uuid.UUID
    character_id: uuid.UUID
    character: CharacterBriefData | None = None
    title: str
    active_branch_id: uuid.UUID | None = None
    model_id: uuid.UUID | None = None
    preset_id: uuid.UUID | None = None
    mounted_worldbook_ids: list[str] = Field(default_factory=list)
    message_count: int = Field(default=0, ge=0)
    is_pinned: bool = False
    is_archived: bool = False
    last_message_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ChatSessionDetailData(ChatSessionSummaryData):
    """会话完整详情响应载荷 (含分支列表、主控台与 6-Tab 状态机)。"""

    branches: list[StoryBranchData] = Field(default_factory=list)
    control_panel: ControlPanelData | None = None
    narrative_state: NarrativeStateData | None = None


class ChatMessageData(BaseModel):
    """单条对话 DAG 消息节点响应载荷。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    branch_id: uuid.UUID
    parent_message_id: uuid.UUID | None = None
    role: MessageRole
    content: str = ""
    thinking_content: str = ""
    status: MessageStatus
    finish_reason: str = ""
    model_key: str = ""
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    charged_currency: CurrencyType = "star"
    charged_amount: int = Field(default=0, ge=0)
    run_id: str = ""
    context_trace_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ChatMessageListData(BaseModel):
    """指定剧情分支的有序祖先链消息列表载荷。"""

    session_id: uuid.UUID
    branch_id: uuid.UUID
    head_message_id: uuid.UUID | None = None
    messages: list[ChatMessageData] = Field(default_factory=list)


class DagNodeData(BaseModel):
    """面向 React Flow + Dagre 拓扑渲染的剧情节点载荷。"""

    id: str
    parent_id: str | None = None
    branch_id: str
    role: MessageRole
    summary: str = ""
    status: MessageStatus
    is_leaf: bool = False
    is_active_branch: bool = False
    is_branch_head: bool = False
    branch_names: list[str] = Field(default_factory=list)
    created_at: datetime


class DagEdgeData(BaseModel):
    """面向 React Flow + Dagre 拓扑渲染的有向边载荷。"""

    id: str
    source: str
    target: str
    branch_id: str
    is_fork_edge: bool = False


class StoryDagData(BaseModel):
    """完整会话剧情 DAG 拓扑与分支目录载荷。"""

    session_id: uuid.UUID
    active_branch_id: uuid.UUID | None = None
    nodes: list[DagNodeData] = Field(default_factory=list)
    edges: list[DagEdgeData] = Field(default_factory=list)
    branches: list[StoryBranchData] = Field(default_factory=list)


class ForkBranchRequest(BaseModel):
    """从任意历史消息节点分叉创建新剧情线请求体。"""

    from_message_id: uuid.UUID
    name: str = Field(..., min_length=1, max_length=120)
    switch_to_new: bool = True

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: object) -> object:
        """规范化分支名称首尾空白。"""
        return value.strip() if isinstance(value, str) else value


class TruncateBranchRequest(BaseModel):
    """将剧情分支回溯截断至指定祖先节点请求体。"""

    keep_until_message_id: uuid.UUID


class TruncateBranchData(BaseModel):
    """剧情分支回溯截断结果载荷。"""

    branch: StoryBranchData
    deleted_message_ids: list[uuid.UUID] = Field(default_factory=list)
    deleted_count: int = Field(default=0, ge=0)


class UpdateBranchRequest(BaseModel):
    """分支重命名或归档状态变更请求体。"""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    status: BranchStatus | None = None

    @field_validator("name", mode="before")
    @classmethod
    def strip_optional_name(cls, value: object) -> object:
        """规范化可选分支名称。"""
        return value.strip() if isinstance(value, str) else value


class ChatStreamRequest(BaseModel):
    """发起三段短事务 SSE 流式对话请求体。"""

    content: str = Field(..., min_length=1, max_length=16000)
    branch_id: uuid.UUID | None = None
    parent_message_id: uuid.UUID | None = None
    model_id: uuid.UUID | None = None
    preset_id: uuid.UUID | None = None

    @field_validator("content", mode="before")
    @classmethod
    def strip_content(cls, value: object) -> object:
        """移除输入正文首尾空白, 拦截纯空白消息。"""
        return value.strip() if isinstance(value, str) else value


class StopStreamData(BaseModel):
    """优雅中止流式对话端点响应载荷。"""

    stream_id: str
    aborted: bool = True
    signal_channel: str


class DeleteResultData(BaseModel):
    """通用资源删除结果载荷。"""

    deleted: bool = True
    target_id: uuid.UUID


class ChatDailyActivityPoint(BaseModel):
    """用户单日对话活跃统计点。"""

    day: str = Field(..., description="UTC 日期 YYYY-MM-DD")
    message_count: int = Field(default=0, ge=0, description="当日有效对话消息数")


class ChatSessionActivityData(BaseModel):
    """当前用户会话历史概览与近 7 日对话活跃统计。"""

    total_sessions: int = Field(default=0, ge=0, description="全部会话数")
    active_sessions: int = Field(default=0, ge=0, description="未归档活跃会话数")
    archived_sessions: int = Field(default=0, ge=0, description="已归档会话数")
    week_total_messages: int = Field(default=0, ge=0, description="近 7 日累计消息轮次")
    daily_counts: list[ChatDailyActivityPoint] = Field(
        default_factory=list, description="近 7 日按日升序对话轮次统计"
    )
    latest_session: ChatSessionSummaryData | None = Field(
        default=None, description="最近一次活跃的未归档续玩会话"
    )


__all__ = [
    "BranchStatus", "CharacterBriefData", "ChatDailyActivityPoint", "ChatMessageData",
    "ChatMessageListData", "ChatSessionActivityData", "ChatSessionDetailData",
    "ChatSessionSummaryData", "ChatStreamRequest",
    "ControlPanelData", "ControlPanelUpdateRequest", "ControlVariableValue",
    "CreateSessionRequest", "CurrencyType", "DagEdgeData", "DagNodeData",
    "DeleteResultData", "ForkBranchRequest", "InventoryItem", "MemoryBlockItem",
    "MessageRole", "MessageStatus", "NarrativeStateData", "NarrativeStateUpdateRequest",
    "ProtagonistState", "QuestItem", "QuestStatus", "RelationshipItem",
    "ReplacementScope", "StopStreamData", "StoryBranchData", "StoryDagData",
    "TextReplacementRule", "TimeLocationState", "TruncateBranchData",
    "TruncateBranchRequest", "UpdateBranchRequest", "UpdateSessionRequest",
    "WorldEventItem",
]
