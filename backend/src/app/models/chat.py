"""对话会话、DAG 剧情分支树、消息节点、38 变量主控台与 6-Tab 叙事状态机 ORM 模型。

通过 ``parent_message_id`` 构建无环对话 DAG 树, 支持任意节点分叉 (Fork) 与截断回溯 (Truncate)。

Usage:
    from app.models.chat import (
        ChatControlPanel,
        ChatMessage,
        ChatNarrativeState,
        ChatSession,
        StoryBranch,
    )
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
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ChatSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """用户与角色卡对话会话主表。"""

    __tablename__ = "chat_sessions"
    __table_args__ = (
        CheckConstraint("message_count >= 0", name="chat_sessions_msg_cnt_non_negative"),
        Index(
            "ix_chat_sessions_user_active",
            "user_id",
            "is_archived",
            "last_message_at",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="会话所属用户 ID",
    )
    character_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("characters.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="关联角色卡 ID",
    )
    title: Mapped[str] = mapped_column(
        String(160),
        nullable=False,
        default="",
        server_default="",
        comment="会话展示标题",
    )
    active_branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
        index=True,
        comment="当前选中的活跃剧情分支 ID",
    )
    model_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("llm_models.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="当前会话选用的 LLM 模型 ID",
    )
    preset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tavern_presets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="当前会话选用的酒馆预设 ID",
    )
    mounted_worldbook_ids: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
        comment="会话显式挂载的世界书 UUID 字符串列表",
    )
    message_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="累计有效消息数",
    )
    is_pinned: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        comment="是否置顶会话",
    )
    is_archived: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        comment="是否归档隐藏",
    )
    last_message_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="最近一次对话消息时间 (UTC)",
    )

    branches: Mapped[list[StoryBranch]] = relationship(
        "StoryBranch",
        back_populates="session",
        cascade="all, delete-orphan",
    )
    control_panel: Mapped[ChatControlPanel | None] = relationship(
        "ChatControlPanel",
        back_populates="session",
        uselist=False,
        cascade="all, delete-orphan",
    )
    narrative_state: Mapped[ChatNarrativeState | None] = relationship(
        "ChatNarrativeState",
        back_populates="session",
        uselist=False,
        cascade="all, delete-orphan",
    )


class StoryBranch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """DAG 剧情分支表 (记录分叉起点与当前叶节点指针)。"""

    __tablename__ = "story_branches"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'archived')", name="story_branches_status_valid"),
        Index("ix_story_branches_session_created", "session_id", "created_at"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="所属对话会话 ID",
    )
    name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        default="主线剧情",
        server_default="主线剧情",
        comment="剧情分支名称",
    )
    parent_branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("story_branches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="父剧情分支 ID",
    )
    fork_message_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
        index=True,
        comment="分叉起点消息节点 ID",
    )
    head_message_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
        index=True,
        comment="分支当前最新叶节点消息 ID",
    )
    is_default: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        comment="是否为主线默认分支",
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="active",
        server_default="active",
        comment="分支状态 (active / archived)",
    )

    session: Mapped[ChatSession] = relationship("ChatSession", back_populates="branches")


class ChatMessage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """对话 DAG 消息节点表 (记录父指针、思考链、Token 消耗与上下文追踪)。"""

    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint(
            "role IN ('system', 'user', 'assistant')",
            name="chat_messages_role_valid",
        ),
        CheckConstraint(
            "status IN ('streaming', 'completed', 'aborted', 'failed')",
            name="chat_messages_status_valid",
        ),
        CheckConstraint("input_tokens >= 0", name="chat_messages_in_tokens_non_negative"),
        CheckConstraint("output_tokens >= 0", name="chat_messages_out_tokens_non_negative"),
        CheckConstraint(
            "charged_currency IN ('star', 'moon')",
            name="chat_messages_currency_valid",
        ),
        CheckConstraint("charged_amount >= 0", name="chat_messages_charged_non_negative"),
        Index(
            "ix_chat_messages_session_branch_created",
            "session_id",
            "branch_id",
            "created_at",
        ),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="所属会话 ID",
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("story_branches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="消息创建时所属分支 ID",
    )
    parent_message_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chat_messages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="DAG 父消息节点 ID (根节点为空)",
    )
    role: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        comment="消息角色 (system / user / assistant)",
    )
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="消息正文内容",
    )
    thinking_content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="模型推理思考链内容",
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="completed",
        server_default="completed",
        comment="消息生成状态 (streaming / completed / aborted / failed)",
    )
    finish_reason: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="",
        server_default="",
        comment="上游生成终止原因",
    )
    model_key: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        default="",
        server_default="",
        comment="生成该消息的模型标识快照",
    )
    input_tokens: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="本轮输入 Token 消耗",
    )
    output_tokens: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="本轮输出 Token 消耗",
    )
    charged_currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="star",
        server_default="star",
        comment="本轮实际结算币种",
    )
    charged_amount: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="本轮实际扣费金额",
    )
    run_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="",
        server_default="",
        index=True,
        comment="单次流式生成执行 ID",
    )
    context_trace_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
        comment="命中世界书、激活 Mod、管线阶段与预算追踪元数据",
    )
    is_deleted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
        comment="是否已软删除",
    )


class ChatControlPanel(TimestampMixin, Base):
    """会话级 38 变量主控台、玩家人设与长期记忆块配置表。"""

    __tablename__ = "chat_control_panels"
    __table_args__ = (CheckConstraint("version >= 1", name="chat_control_panel_version_positive"),)

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        primary_key=True,
        comment="关联对话会话 ID",
    )
    user_name: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
        default="旅人",
        server_default="旅人",
        comment="当前剧情中玩家扮演称呼",
    )
    user_persona: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="玩家人设与背景描述",
    )
    custom_prompt: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
        comment="用户自定义系统指令补充",
    )
    variables_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
        comment="38 项主控参数键值对 (文风、节奏、规则与状态机控制)",
    )
    memory_blocks_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
        comment="用户置顶长期记忆块数组",
    )
    text_replacements_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
        comment="会话词表替换规则数组",
    )
    bgm_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
        comment="是否开启环境背景音偏好",
    )
    tts_voice: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="",
        server_default="",
        comment="会话默认 TTS 音色标识",
    )
    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
        comment="配置乐观锁版本号",
    )

    session: Mapped[ChatSession] = relationship("ChatSession", back_populates="control_panel")


class ChatNarrativeState(TimestampMixin, Base):
    """会话级 6-Tab 结构化叙事状态机表 (纯语义数据, 零样式类污染)。"""

    __tablename__ = "chat_narrative_states"
    __table_args__ = (
        CheckConstraint("turn_count >= 0", name="chat_narrative_turn_non_negative"),
        CheckConstraint("version >= 1", name="chat_narrative_version_positive"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        primary_key=True,
        comment="关联对话会话 ID",
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
        index=True,
        comment="最近同步该状态机的剧情分支 ID",
    )
    turn_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="叙事推进总回合数",
    )
    time_location_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
        comment="Tab 1: 当前时空、天气与场景环境状态",
    )
    protagonist_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
        comment="Tab 2: 主角状态、属性数值与 Buff 列表",
    )
    relationships_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
        comment="Tab 3: NPC 好感度、立场与羁绊关系列表",
    )
    inventory_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
        comment="Tab 4: 背包道具、装备与关键线索列表",
    )
    quests_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
        comment="Tab 5: 活跃与已完成剧情任务目标列表",
    )
    events_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
        comment="Tab 6: 世界大事件与剧情里程碑记录",
    )
    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
        comment="状态机乐观锁版本号",
    )

    session: Mapped[ChatSession] = relationship("ChatSession", back_populates="narrative_state")


__all__ = [
    "ChatControlPanel",
    "ChatMessage",
    "ChatNarrativeState",
    "ChatSession",
    "StoryBranch",
]
