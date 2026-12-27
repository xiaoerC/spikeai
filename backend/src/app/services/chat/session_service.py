"""对话会话生命周期与分支祖先链消息查询领域服务。

负责会话创建 (自动初始化主线分支、38 项默认变量主控台、6-Tab 状态机与可选开场白)、
会话分页/详情/编辑/删除与分支祖先链消息读取, 并代理主控台、状态机与消息软删操作。

Usage:
    from app.services.chat.session_service import ChatSessionService
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenException, NotFoundException
from app.core.response import PaginatedData
from app.models.character import Character, CharacterMetrics
from app.models.chat import (
    ChatControlPanel,
    ChatMessage,
    ChatNarrativeState,
    ChatSession,
    StoryBranch,
)
from app.models.llm import LLMModel
from app.models.tavern import TavernPreset
from app.models.user import UserProfile
from app.schemas.chat import (
    CharacterBriefData,
    ChatDailyActivityPoint,
    ChatMessageData,
    ChatMessageListData,
    ChatSessionActivityData,
    ChatSessionDetailData,
    ChatSessionSummaryData,
    ControlPanelData,
    ControlPanelUpdateRequest,
    CreateSessionRequest,
    DeleteResultData,
    NarrativeStateData,
    NarrativeStateUpdateRequest,
    StoryBranchData,
    UpdateSessionRequest,
)
from app.services.chat.narrative_engine import (
    DEFAULT_CONTROL_VARIABLES,
    build_default_narrative_state_payloads,
    to_narrative_state_data,
)
from app.services.chat.session_state_service import (
    delete_session_message,
    get_session_control_panel,
    get_session_narrative_state,
    load_owned_session,
    to_control_panel_data,
    update_session_control_panel,
    update_session_narrative_state,
)
from app.services.tree_service import get_branch_ancestor_chain


def _render_greeting(template: str, *, char_name: str, user_name: str) -> str:
    """渲染角色开场白中的 ``{{char}}`` 与 ``{{user}}`` 占位符。"""
    return (
        template.replace("{{char}}", char_name)
        .replace("{{CHAR}}", char_name)
        .replace("{{user}}", user_name)
        .replace("{{USER}}", user_name)
    )


def _to_session_summary(
    session: ChatSession,
    character: Character | None,
) -> ChatSessionSummaryData:
    """组装单条会话摘要响应模型。"""
    char_brief = CharacterBriefData.model_validate(character) if character is not None else None
    return ChatSessionSummaryData(
        id=session.id,
        character_id=session.character_id,
        character=char_brief,
        title=session.title,
        active_branch_id=session.active_branch_id,
        model_id=session.model_id,
        preset_id=session.preset_id,
        mounted_worldbook_ids=list(session.mounted_worldbook_ids or ()),
        message_count=session.message_count,
        is_pinned=session.is_pinned,
        is_archived=session.is_archived,
        last_message_at=session.last_message_at,
        created_at=session.created_at or datetime.now(UTC),
        updated_at=session.updated_at or datetime.now(UTC),
    )


async def _validate_optional_model_and_preset(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    model_id: uuid.UUID | None,
    preset_id: uuid.UUID | None,
) -> None:
    """校验可选指定的 LLM 模型与酒馆预设是否真实存在且对当前用户可用。"""
    if model_id is not None:
        m_stmt = select(LLMModel).where(
            LLMModel.id == model_id,
            LLMModel.is_enabled.is_(True),
            LLMModel.is_public.is_(True),
        )
        if (await db.execute(m_stmt)).scalar_one_or_none() is None:
            raise NotFoundException("指定的模型不存在或未启用", details={"model_id": str(model_id)})
    if preset_id is not None:
        p_stmt = select(TavernPreset).where(
            TavernPreset.id == preset_id,
            TavernPreset.is_active.is_(True),
        )
        preset = (await db.execute(p_stmt)).scalar_one_or_none()
        if preset is None:
            raise NotFoundException("指定的酒馆预设不存在", details={"preset_id": str(preset_id)})
        if preset.scope != "system" and preset.owner_user_id != user_id:
            raise ForbiddenException("无权使用他人的私有酒馆预设")


def _select_greeting_text(character: Character, greeting_index: int) -> str:
    """按索引从主开场白或备用开场白列表挑选初始开场白文本。"""
    if greeting_index == 0:
        return character.first_message.strip()
    if greeting_index > 0:
        alts = character.alternate_greetings or []
        idx = greeting_index - 1
        if 0 <= idx < len(alts) and isinstance(alts[idx], str):
            return alts[idx].strip()
        return character.first_message.strip()
    return ""


def _build_initial_session_records(
    *,
    user_id: uuid.UUID,
    character: Character,
    payload: CreateSessionRequest,
    user_name: str,
    now: datetime,
) -> tuple[ChatSession, StoryBranch, ChatControlPanel, ChatNarrativeState]:
    """构造新会话的会话主表、默认主线分支、38 变量主控台与 6-Tab 状态机初始实体。"""
    session_id, branch_id = uuid.uuid4(), uuid.uuid4()
    session_title = (payload.title or f"与 {character.name} 的故事")[:160]
    session = ChatSession(
        id=session_id, user_id=user_id, character_id=character.id, title=session_title,
        active_branch_id=branch_id, model_id=payload.model_id, preset_id=payload.preset_id,
        mounted_worldbook_ids=[str(wid) for wid in payload.mounted_worldbook_ids],
        message_count=0, is_pinned=False, is_archived=False, last_message_at=None,
        created_at=now, updated_at=now,
    )
    main_branch = StoryBranch(
        id=branch_id, session_id=session_id, name="主线剧情", parent_branch_id=None,
        fork_message_id=None, head_message_id=None, is_default=True, status="active",
        created_at=now, updated_at=now,
    )
    control_panel = ChatControlPanel(
        session_id=session_id, user_name=user_name[:80], user_persona="", custom_prompt="",
        variables_json=dict(DEFAULT_CONTROL_VARIABLES), memory_blocks_json=[],
        text_replacements_json=[], bgm_enabled=True, tts_voice="", version=1,
        created_at=now, updated_at=now,
    )
    init_tabs = build_default_narrative_state_payloads(
        user_name=user_name, character_name=character.name
    )
    narrative_state = ChatNarrativeState(
        session_id=session_id, branch_id=branch_id, turn_count=0,
        time_location_json=init_tabs["time_location_json"],
        protagonist_json=init_tabs["protagonist_json"],
        relationships_json=init_tabs["relationships_json"],
        inventory_json=init_tabs["inventory_json"],
        quests_json=init_tabs["quests_json"],
        events_json=init_tabs["events_json"],
        version=1, created_at=now, updated_at=now,
    )
    return session, main_branch, control_panel, narrative_state


class ChatSessionService:
    """C 端对话会话、消息链、主控台与叙事状态机领域服务。"""

    @staticmethod
    async def get_session_activity(
        db: AsyncSession,
        user_id: uuid.UUID,
    ) -> ChatSessionActivityData:
        """汇总当前用户会话数、最近续玩会话与近 7 日每日对话消息柱状图。"""
        all_sessions = list(
            (
                await db.execute(
                    select(ChatSession)
                    .where(ChatSession.user_id == user_id)
                    .order_by(
                        ChatSession.last_message_at.desc().nullslast(),
                        ChatSession.updated_at.desc(),
                    )
                )
            ).scalars().all()
        )
        total_sessions = len(all_sessions)
        archived_sessions = sum(1 for s in all_sessions if s.is_archived)
        active_sessions = total_sessions - archived_sessions
        latest_row = next((s for s in all_sessions if not s.is_archived), None)
        latest_summary: ChatSessionSummaryData | None = None
        if latest_row is not None:
            char = (
                await db.execute(select(Character).where(Character.id == latest_row.character_id))
            ).scalar_one_or_none()
            latest_summary = _to_session_summary(latest_row, char)

        today = datetime.now(UTC).date()
        days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
        since_dt = datetime.combine(days[0], datetime.min.time(), tzinfo=UTC)
        day_counts: dict[str, int] = {d.isoformat(): 0 for d in days}

        if all_sessions:
            sess_ids = [s.id for s in all_sessions]
            msg_times = (
                await db.execute(
                    select(ChatMessage.created_at).where(
                        ChatMessage.session_id.in_(sess_ids),
                        ChatMessage.is_deleted.is_(False),
                        ChatMessage.created_at >= since_dt,
                    )
                )
            ).scalars().all()
            for ts in msg_times:
                if ts is not None:
                    day_key = ts.astimezone(UTC).date().isoformat()
                    if day_key in day_counts:
                        day_counts[day_key] += 1

        daily_points = [
            ChatDailyActivityPoint(day=k, message_count=v) for k, v in day_counts.items()
        ]
        return ChatSessionActivityData(
            total_sessions=total_sessions,
            active_sessions=active_sessions,
            archived_sessions=archived_sessions,
            week_total_messages=sum(p.message_count for p in daily_points),
            daily_counts=daily_points,
            latest_session=latest_summary,
        )

    @staticmethod
    async def list_sessions(
        db: AsyncSession,
        user_id: uuid.UUID,
        *,
        page: int = 1,
        page_size: int = 20,
        character_id: uuid.UUID | None = None,
        include_archived: bool = False,
    ) -> PaginatedData[ChatSessionSummaryData]:
        """分页查询当前用户会话列表 (置顶优先, 随后按最近消息时间倒序)。"""
        filters = [ChatSession.user_id == user_id]
        if not include_archived:
            filters.append(ChatSession.is_archived.is_(False))
        if character_id is not None:
            filters.append(ChatSession.character_id == character_id)

        cnt_stmt = select(func.count(ChatSession.id)).where(*filters)
        total = int((await db.execute(cnt_stmt)).scalar_one() or 0)
        stmt = (
            select(ChatSession)
            .where(*filters)
            .order_by(
                ChatSession.is_pinned.desc(),
                ChatSession.last_message_at.desc().nullslast(),
                ChatSession.created_at.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        sessions = list((await db.execute(stmt)).scalars().all())
        char_ids = list({s.character_id for s in sessions})
        char_map: dict[uuid.UUID, Character] = {}
        if char_ids:
            c_stmt = select(Character).where(Character.id.in_(char_ids))
            char_map = {c.id: c for c in (await db.execute(c_stmt)).scalars().all()}

        items = [_to_session_summary(s, char_map.get(s.character_id)) for s in sessions]
        return PaginatedData[ChatSessionSummaryData](
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            has_more=(page * page_size) < total,
        )

    @staticmethod
    async def create_session(
        db: AsyncSession,
        user_id: uuid.UUID,
        payload: CreateSessionRequest,
        *,
        commit: bool = True,
    ) -> ChatSessionDetailData:
        """创建角色会话, 初始化主线分支、38 项默认变量主控台、6-Tab 状态机与可选开场白。"""
        c_stmt = select(Character).where(Character.id == payload.character_id)
        character = (await db.execute(c_stmt)).scalar_one_or_none()
        if character is None or character.status in ("banned", "deleted"):
            raise NotFoundException(
                "目标角色卡不存在或已下架",
                details={"character_id": str(payload.character_id)},
            )
        if character.status != "published" and character.creator_id != user_id:
            raise ForbiddenException("无权与未公开的私有角色卡开启对话")

        await _validate_optional_model_and_preset(
            db,
            user_id=user_id,
            model_id=payload.model_id,
            preset_id=payload.preset_id,
        )

        user_name = payload.user_name or ""
        if not user_name:
            prof_stmt = select(UserProfile.username).where(UserProfile.user_id == user_id)
            profile_name = (await db.execute(prof_stmt)).scalar_one_or_none()
            user_name = str(profile_name).strip() if profile_name else "旅人"

        now = datetime.now(UTC)
        session, main_branch, control_panel, narrative_state = _build_initial_session_records(
            user_id=user_id,
            character=character,
            payload=payload,
            user_name=user_name,
            now=now,
        )
        # 严格按 PostgreSQL 外键拓扑分步落盘: session -> main_branch -> 附属状态与开场白消息
        db.add(session)
        await db.flush()
        db.add(main_branch)
        await db.flush()
        db.add_all((control_panel, narrative_state))

        if greeting_text := _select_greeting_text(character, payload.greeting_index):
            rendered = _render_greeting(
                greeting_text, char_name=character.name, user_name=user_name
            )
            greeting_msg = ChatMessage(
                id=uuid.uuid4(), session_id=session.id, branch_id=main_branch.id,
                parent_message_id=None, role="assistant", content=rendered,
                thinking_content="", status="completed", finish_reason="greeting",
                model_key="", input_tokens=0, output_tokens=0, charged_currency="star",
                charged_amount=0, run_id="", context_trace_json={"source": "character_greeting"},
                is_deleted=False, created_at=now, updated_at=now,
            )
            db.add(greeting_msg)
            await db.flush()
            main_branch.head_message_id = greeting_msg.id
            session.message_count = 1
            session.last_message_at = now

        metrics_stmt = select(CharacterMetrics).where(CharacterMetrics.character_id == character.id)
        metrics = (await db.execute(metrics_stmt)).scalar_one_or_none()
        if metrics is not None:
            metrics.chat_count += 1
            metrics.updated_at = now

        await db.flush()
        if commit:
            await db.commit()

        summary = _to_session_summary(session, character)
        return ChatSessionDetailData(
            **summary.model_dump(),
            branches=[StoryBranchData.model_validate(main_branch)],
            control_panel=to_control_panel_data(control_panel),
            narrative_state=to_narrative_state_data(narrative_state),
        )

    @staticmethod
    async def get_session_detail(
        db: AsyncSession,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
    ) -> ChatSessionDetailData:
        """获取会话完整详情 (含角色摘要、全部分支、主控台与 6-Tab 状态机)。"""
        session = await load_owned_session(db, user_id, session_id, with_relations=True)
        c_stmt = select(Character).where(Character.id == session.character_id)
        character = (await db.execute(c_stmt)).scalar_one_or_none()
        epoch = datetime.min.replace(tzinfo=UTC)
        sorted_branches = sorted(
            session.branches,
            key=lambda b: (not b.is_default, b.created_at or epoch),
        )
        summary = _to_session_summary(session, character)
        return ChatSessionDetailData(
            **summary.model_dump(),
            branches=[StoryBranchData.model_validate(b) for b in sorted_branches],
            control_panel=(
                to_control_panel_data(session.control_panel)
                if session.control_panel is not None
                else None
            ),
            narrative_state=(
                to_narrative_state_data(session.narrative_state)
                if session.narrative_state is not None
                else None
            ),
        )

    @staticmethod
    async def update_session(
        db: AsyncSession,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        payload: UpdateSessionRequest,
        *,
        commit: bool = True,
    ) -> ChatSessionSummaryData:
        """更新会话标题、置顶、归档、选用模型、酒馆预设或挂载世界书列表。"""
        session = await load_owned_session(db, user_id, session_id)
        await _validate_optional_model_and_preset(
            db,
            user_id=user_id,
            model_id=payload.model_id,
            preset_id=payload.preset_id,
        )
        fields_set = payload.model_fields_set
        if "title" in fields_set and payload.title is not None:
            session.title = payload.title
        if "is_pinned" in fields_set and payload.is_pinned is not None:
            session.is_pinned = payload.is_pinned
        if "is_archived" in fields_set and payload.is_archived is not None:
            session.is_archived = payload.is_archived
        if "model_id" in fields_set:
            session.model_id = payload.model_id
        if "preset_id" in fields_set:
            session.preset_id = payload.preset_id
        if "mounted_worldbook_ids" in fields_set and payload.mounted_worldbook_ids is not None:
            session.mounted_worldbook_ids = [str(wid) for wid in payload.mounted_worldbook_ids]
        session.updated_at = datetime.now(UTC)
        await db.flush()
        if commit:
            await db.commit()
        c_stmt = select(Character).where(Character.id == session.character_id)
        character = (await db.execute(c_stmt)).scalar_one_or_none()
        return _to_session_summary(session, character)

    @staticmethod
    async def delete_session(
        db: AsyncSession,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        *,
        commit: bool = True,
    ) -> DeleteResultData:
        """删除当前用户拥有的对话会话 (级联清理分支、消息、主控台与状态机)。"""
        session = await load_owned_session(db, user_id, session_id)
        await db.delete(session)
        await db.flush()
        if commit:
            await db.commit()
        return DeleteResultData(deleted=True, target_id=session_id)

    @staticmethod
    async def list_messages(
        db: AsyncSession,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        *,
        branch_id: uuid.UUID | None = None,
    ) -> ChatMessageListData:
        """按当前活跃或指定分支返回从根节点到叶节点的有序祖先链消息列表。"""
        session = await load_owned_session(db, user_id, session_id)
        target_branch_id = branch_id or session.active_branch_id
        if target_branch_id is None:
            b_stmt = (
                select(StoryBranch)
                .where(StoryBranch.session_id == session.id)
                .order_by(StoryBranch.is_default.desc(), StoryBranch.created_at.asc())
                .limit(1)
            )
            branch = (await db.execute(b_stmt)).scalar_one_or_none()
        else:
            b_stmt = select(StoryBranch).where(
                StoryBranch.id == target_branch_id,
                StoryBranch.session_id == session.id,
            )
            branch = (await db.execute(b_stmt)).scalar_one_or_none()
        if branch is None:
            raise NotFoundException("目标剧情分支不存在")

        chain = await get_branch_ancestor_chain(db, session.id, branch.head_message_id)
        return ChatMessageListData(
            session_id=session.id,
            branch_id=branch.id,
            head_message_id=branch.head_message_id,
            messages=[ChatMessageData.model_validate(m) for m in chain],
        )

    @staticmethod
    async def delete_message(
        db: AsyncSession,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        message_id: uuid.UUID,
        *,
        commit: bool = True,
    ) -> DeleteResultData:
        """软删除指定消息节点并在命中分支 head 时自动回退至其父节点。"""
        return await delete_session_message(
            db, user_id, session_id, message_id, commit=commit
        )

    @staticmethod
    async def get_control_panel(
        db: AsyncSession,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
    ) -> ControlPanelData:
        """查询会话 38 变量主控台配置。"""
        return await get_session_control_panel(db, user_id, session_id)

    @staticmethod
    async def update_control_panel(
        db: AsyncSession,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        payload: ControlPanelUpdateRequest,
        *,
        commit: bool = True,
    ) -> ControlPanelData:
        """更新 38 变量主控台、玩家人设与长期记忆块 (支持乐观锁)。"""
        return await update_session_control_panel(
            db, user_id, session_id, payload, commit=commit
        )

    @staticmethod
    async def get_narrative_state(
        db: AsyncSession,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
    ) -> NarrativeStateData:
        """查询会话 6-Tab 结构化叙事状态机快照。"""
        return await get_session_narrative_state(db, user_id, session_id)

    @staticmethod
    async def update_narrative_state(
        db: AsyncSession,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        payload: NarrativeStateUpdateRequest,
        *,
        commit: bool = True,
    ) -> NarrativeStateData:
        """人工更新 6-Tab 叙事状态机 (强净化样式污染并校验乐观锁版本号)。"""
        return await update_session_narrative_state(
            db, user_id, session_id, payload, commit=commit
        )


__all__ = ["ChatSessionService"]
