"""对话会话 38 变量主控台、6-Tab 叙事状态机读写与消息软删辅助服务。

负责会话归属权限校验、单条消息软删 (含分支 head 自动回退) 以及带乐观锁校验的
38 项主控变量配置与 6-Tab 纯语义状态机查询更新。

Usage:
    from app.services.chat.session_state_service import (
        delete_session_message,
        get_session_control_panel,
        get_session_narrative_state,
        load_owned_session,
        to_control_panel_data,
        update_session_control_panel,
        update_session_narrative_state,
    )
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import (
    BadRequestException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
)
from app.models.chat import (
    ChatControlPanel,
    ChatMessage,
    ChatNarrativeState,
    ChatSession,
    StoryBranch,
)
from app.schemas.chat import (
    ControlPanelData,
    ControlPanelUpdateRequest,
    DeleteResultData,
    MemoryBlockItem,
    NarrativeStateData,
    NarrativeStateUpdateRequest,
    TextReplacementRule,
)
from app.services.chat.narrative_engine import (
    DEFAULT_CONTROL_VARIABLES,
    merge_control_variables,
    sanitize_semantic_text,
    to_narrative_state_data,
)


def to_control_panel_data(panel: ChatControlPanel) -> ControlPanelData:
    """将 ORM ``ChatControlPanel`` 转为强类型响应模型并补全 38 项默认主控变量。"""
    memory_blocks = [
        MemoryBlockItem.model_validate(item)
        for item in (panel.memory_blocks_json or ())
        if isinstance(item, dict)
    ]
    replacements = [
        TextReplacementRule.model_validate(item)
        for item in (panel.text_replacements_json or ())
        if isinstance(item, dict)
    ]
    return ControlPanelData(
        session_id=panel.session_id,
        user_name=panel.user_name,
        user_persona=panel.user_persona,
        custom_prompt=panel.custom_prompt,
        variables=merge_control_variables(panel.variables_json),
        memory_blocks=memory_blocks,
        text_replacements=replacements,
        bgm_enabled=panel.bgm_enabled,
        tts_voice=panel.tts_voice,
        version=panel.version,
        updated_at=panel.updated_at or datetime.now(UTC),
    )


async def load_owned_session(
    db: AsyncSession,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    *,
    with_relations: bool = False,
) -> ChatSession:
    """加载会话并强校验归属权限 (不存在 404, 非本人 403)。"""
    stmt = select(ChatSession).where(ChatSession.id == session_id)
    if with_relations:
        stmt = stmt.options(
            selectinload(ChatSession.branches),
            selectinload(ChatSession.control_panel),
            selectinload(ChatSession.narrative_state),
        )
    session = (await db.execute(stmt)).scalar_one_or_none()
    if session is None:
        raise NotFoundException("对话会话不存在", details={"session_id": str(session_id)})
    if session.user_id != user_id:
        raise ForbiddenException("无权访问该对话会话")
    return session


async def delete_session_message(
    db: AsyncSession,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    message_id: uuid.UUID,
    *,
    commit: bool = True,
) -> DeleteResultData:
    """软删除指定消息节点; 若该节点为某分支 head 指针则自动回退至其父节点。"""
    session = await load_owned_session(db, user_id, session_id)
    m_stmt = select(ChatMessage).where(
        ChatMessage.id == message_id,
        ChatMessage.session_id == session.id,
        ChatMessage.is_deleted.is_(False),
    )
    msg = (await db.execute(m_stmt)).scalar_one_or_none()
    if msg is None:
        raise NotFoundException("目标消息不存在", details={"message_id": str(message_id)})

    now = datetime.now(UTC)
    msg.is_deleted = True
    msg.updated_at = now
    session.message_count = max(0, session.message_count - 1)
    session.updated_at = now

    b_stmt = select(StoryBranch).where(
        StoryBranch.session_id == session.id,
        StoryBranch.head_message_id == msg.id,
    )
    for br in (await db.execute(b_stmt)).scalars().all():
        br.head_message_id = msg.parent_message_id
        br.updated_at = now

    await db.flush()
    if commit:
        await db.commit()
    return DeleteResultData(deleted=True, target_id=message_id)


async def get_session_control_panel(
    db: AsyncSession,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> ControlPanelData:
    """查询会话 38 变量主控台配置 (缺失时自动返回默认基线)。"""
    session = await load_owned_session(db, user_id, session_id)
    p_stmt = select(ChatControlPanel).where(ChatControlPanel.session_id == session.id)
    panel = (await db.execute(p_stmt)).scalar_one_or_none()
    if panel is None:
        return ControlPanelData(
            session_id=session.id,
            user_name="旅人",
            variables=dict(DEFAULT_CONTROL_VARIABLES),
            version=1,
            updated_at=datetime.now(UTC),
        )
    return to_control_panel_data(panel)


async def update_session_control_panel(
    db: AsyncSession,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    payload: ControlPanelUpdateRequest,
    *,
    commit: bool = True,
) -> ControlPanelData:
    """更新 38 变量主控台、玩家人设与长期记忆块 (支持乐观锁版本校验)。"""
    session = await load_owned_session(db, user_id, session_id)
    p_stmt = select(ChatControlPanel).where(ChatControlPanel.session_id == session.id)
    panel = (await db.execute(p_stmt)).scalar_one_or_none()
    now = datetime.now(UTC)
    if panel is None:
        panel = ChatControlPanel(
            session_id=session.id,
            user_name="旅人",
            variables_json=dict(DEFAULT_CONTROL_VARIABLES),
            version=1,
            created_at=now,
            updated_at=now,
        )
        db.add(panel)

    if payload.expected_version is not None and panel.version != payload.expected_version:
        raise ConflictException(
            "主控台配置已被其他请求更新, 请刷新后重试",
            details={"current_version": panel.version},
        )
    if payload.user_name is not None:
        panel.user_name = payload.user_name
    if payload.user_persona is not None:
        panel.user_persona = payload.user_persona
    if payload.custom_prompt is not None:
        panel.custom_prompt = payload.custom_prompt
    if payload.variables is not None:
        panel.variables_json = merge_control_variables(panel.variables_json, payload.variables)
    if payload.memory_blocks is not None:
        panel.memory_blocks_json = [b.model_dump(mode="json") for b in payload.memory_blocks]
    if payload.text_replacements is not None:
        panel.text_replacements_json = [
            r.model_dump(mode="json") for r in payload.text_replacements
        ]
    if payload.bgm_enabled is not None:
        panel.bgm_enabled = payload.bgm_enabled
    if payload.tts_voice is not None:
        panel.tts_voice = payload.tts_voice

    panel.version += 1
    panel.updated_at = now
    await db.flush()
    if commit:
        await db.commit()
    return to_control_panel_data(panel)


async def get_session_narrative_state(
    db: AsyncSession,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> NarrativeStateData:
    """查询会话 6-Tab 结构化叙事状态机快照。"""
    session = await load_owned_session(db, user_id, session_id)
    s_stmt = select(ChatNarrativeState).where(ChatNarrativeState.session_id == session.id)
    state = (await db.execute(s_stmt)).scalar_one_or_none()
    if state is None:
        return NarrativeStateData(
            session_id=session.id,
            branch_id=session.active_branch_id,
            turn_count=0,
            version=1,
            updated_at=datetime.now(UTC),
        )
    return to_narrative_state_data(state)


async def update_session_narrative_state(
    db: AsyncSession,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    payload: NarrativeStateUpdateRequest,
    *,
    commit: bool = True,
) -> NarrativeStateData:
    """人工更新 6-Tab 叙事状态机 (强净化样式污染并校验乐观锁版本号)。"""
    session = await load_owned_session(db, user_id, session_id)
    s_stmt = select(ChatNarrativeState).where(ChatNarrativeState.session_id == session.id)
    state = (await db.execute(s_stmt)).scalar_one_or_none()
    now = datetime.now(UTC)
    if state is None:
        state = ChatNarrativeState(
            session_id=session.id,
            branch_id=session.active_branch_id,
            turn_count=0,
            version=1,
            created_at=now,
            updated_at=now,
        )
        db.add(state)

    if payload.expected_version is not None and state.version != payload.expected_version:
        raise ConflictException(
            "叙事状态机版本已过期, 请刷新后重试",
            details={"current_version": state.version},
        )
    if payload.branch_id is not None:
        br_stmt = select(StoryBranch.id).where(
            StoryBranch.id == payload.branch_id,
            StoryBranch.session_id == session.id,
        )
        if (await db.execute(br_stmt)).scalar_one_or_none() is None:
            raise BadRequestException("指定的分支不属于当前会话")
        state.branch_id = payload.branch_id
    if payload.turn_count is not None:
        state.turn_count = payload.turn_count
    if payload.time_location is not None:
        raw_tl = payload.time_location.model_dump(mode="json")
        state.time_location_json = {
            k: sanitize_semantic_text(str(v), max_len=200) for k, v in raw_tl.items()
        }
    if payload.protagonist is not None:
        raw_p = payload.protagonist.model_dump(mode="json")
        for k in ("name", "title", "mood", "status_summary"):
            raw_p[k] = sanitize_semantic_text(str(raw_p.get(k, "")), max_len=400)
        state.protagonist_json = raw_p
    if payload.relationships is not None:
        state.relationships_json = [r.model_dump(mode="json") for r in payload.relationships]
    if payload.inventory is not None:
        state.inventory_json = [i.model_dump(mode="json") for i in payload.inventory]
    if payload.quests is not None:
        state.quests_json = [q.model_dump(mode="json") for q in payload.quests]
    if payload.events is not None:
        state.events_json = [e.model_dump(mode="json") for e in payload.events]

    state.version += 1
    state.updated_at = now
    await db.flush()
    if commit:
        await db.commit()
    return to_narrative_state_data(state)


__all__ = [
    "delete_session_message",
    "get_session_control_panel",
    "get_session_narrative_state",
    "load_owned_session",
    "to_control_panel_data",
    "update_session_control_panel",
    "update_session_narrative_state",
]
