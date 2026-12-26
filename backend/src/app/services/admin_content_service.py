"""管理后台角色卡审核与分支感知对话只读审计服务。

关键不变量:
- 角色卡与会话分页查询的 ``count`` 与 ``items`` 严格共享同一份过滤条件;
- 角色卡审核状态流转 (approve / ban / restore_draft) 同事务落盘不可篡改审计日志;
- 对话与分支查询为纯只读审计, 严禁篡改或删除用户消息。

Usage:
    from app.services import admin_content_service
"""

from __future__ import annotations

import uuid
from collections import Counter
from datetime import UTC, datetime
from typing import Any, Literal, cast

from fastapi import Request
from sqlalchemy import Text, func, or_, select
from sqlalchemy import cast as sa_cast
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.audit import record_audit_log
from app.core.errors import BadRequestException, NotFoundException
from app.core.response import PaginatedData
from app.models.admin import AdminUser
from app.models.character import Character, CharacterMetrics
from app.models.chat import ChatMessage, ChatSession, StoryBranch
from app.models.user import User, UserProfile
from app.schemas import admin_content as s


def _like_pattern(keyword: str) -> str:
    escaped = keyword.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


async def _finish_audit(
    db: AsyncSession,
    *,
    operator: AdminUser,
    action: str,
    rtype: str,
    rid: str,
    detail: dict[str, Any],
    request: Request | None,
) -> None:
    """刷新变更、写入不可篡改审计日志并原子提交当前事务。"""
    await db.flush()
    await record_audit_log(
        db,
        actor_type="admin",
        actor_id=operator.id,
        actor_name=operator.username,
        action=action,
        resource_type=rtype,
        resource_id=rid,
        status="success",
        detail=detail,
        request=request,
    )
    await db.commit()


def _page[T](items: list[T], total: int, page: int, page_size: int) -> PaginatedData[T]:
    offset = (page - 1) * page_size
    return PaginatedData[T](
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        has_more=(offset + len(items)) < total,
    )


# ---------------------------------------------------------------------------
# 一、角色卡审核治理
# ---------------------------------------------------------------------------


def _character_to_item(
    ch: Character, met: CharacterMetrics | None, email: str | None, uname: str | None
) -> s.AdminCharacterItemOut:
    return s.AdminCharacterItemOut(
        id=ch.id,
        creator_id=ch.creator_id,
        creator_email=email,
        creator_username=uname,
        name=ch.name,
        tagline=ch.tagline or "",
        category=ch.category,
        avatar_url=ch.avatar_url or "",
        tags=list(ch.tags or []),
        spec_version=cast(Literal["v2", "v3"], ch.spec_version),
        is_nsfw=ch.is_nsfw,
        status=cast(s.CharacterStatus, ch.status),
        review_note=ch.review_note or "",
        published_at=ch.published_at,
        chat_count=met.chat_count if met is not None else 0,
        message_count=met.message_count if met is not None else 0,
        like_count=met.like_count if met is not None else 0,
        favorite_count=met.favorite_count if met is not None else 0,
        hot_score=met.hot_score if met is not None else 0.0,
        created_at=ch.created_at,
        updated_at=ch.updated_at,
    )


async def list_characters(
    db: AsyncSession,
    *,
    keyword: str | None = None,
    status: str | None = None,
    category: str | None = None,
    is_nsfw: bool | None = None,
    creator_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedData[s.AdminCharacterItemOut]:
    """分页查询全站角色卡 (``count`` 与列表共享完全一致的 ``filters``)。"""
    filters: list[ColumnElement[bool]] = []
    if keyword and keyword.strip():
        pat = _like_pattern(keyword)
        filters.append(
            or_(
                Character.name.ilike(pat, escape="\\"),
                Character.tagline.ilike(pat, escape="\\"),
                Character.description.ilike(pat, escape="\\"),
                sa_cast(Character.tags, Text).ilike(pat, escape="\\"),
            )
        )
    if status and status.strip():
        filters.append(Character.status == status.strip())
    if category and category.strip():
        filters.append(Character.category == category.strip())
    if is_nsfw is not None:
        filters.append(Character.is_nsfw.is_(is_nsfw))
    if creator_id is not None:
        filters.append(Character.creator_id == creator_id)

    cnt_q = select(func.count(Character.id)).where(*filters)
    total = int((await db.execute(cnt_q)).scalar_one() or 0)
    rows_q = (
        select(Character, CharacterMetrics, User.email, UserProfile.username)
        .outerjoin(CharacterMetrics, CharacterMetrics.character_id == Character.id)
        .outerjoin(User, User.id == Character.creator_id)
        .outerjoin(UserProfile, UserProfile.user_id == Character.creator_id)
        .where(*filters)
        .order_by(Character.created_at.desc(), Character.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [_character_to_item(c, m, e, u) for c, m, e, u in (await db.execute(rows_q)).all()]
    return _page(items, total, page, page_size)


async def get_character_detail(
    db: AsyncSession, character_id: uuid.UUID
) -> s.AdminCharacterDetailOut:
    """查询角色卡完整审核正文、状态与聚合指标。"""
    q = (
        select(Character, CharacterMetrics, User.email, UserProfile.username)
        .outerjoin(CharacterMetrics, CharacterMetrics.character_id == Character.id)
        .outerjoin(User, User.id == Character.creator_id)
        .outerjoin(UserProfile, UserProfile.user_id == Character.creator_id)
        .where(Character.id == character_id)
    )
    row = (await db.execute(q)).one_or_none()
    if row is None:
        raise NotFoundException("角色卡不存在", details={"character_id": str(character_id)})
    ch, met, email, uname = row
    met_out = (
        s.AdminCharacterMetricsOut.model_validate(met)
        if met is not None
        else s.AdminCharacterMetricsOut()
    )
    return s.AdminCharacterDetailOut(
        **_character_to_item(ch, met, email, uname).model_dump(),
        banner_url=ch.banner_url or "",
        description=ch.description or "",
        personality=ch.personality or "",
        scenario=ch.scenario or "",
        first_message=ch.first_message or "",
        alternate_greetings=list(ch.alternate_greetings or []),
        example_dialogues=ch.example_dialogues or "",
        system_prompt=ch.system_prompt or "",
        post_history_instructions=ch.post_history_instructions or "",
        creator_notes=ch.creator_notes or "",
        prologue_html=ch.prologue_html or "",
        character_version=ch.character_version or "1.0.0",
        source_card_sha256=ch.source_card_sha256 or "",
        metrics=met_out,
    )


async def review_character(
    db: AsyncSession,
    *,
    operator: AdminUser,
    character_id: uuid.UUID,
    payload: s.AdminCharacterReviewRequest,
    request: Request | None = None,
) -> s.AdminCharacterReviewOut:
    """执行角色卡运营审核 (approve / ban / restore_draft) 并同事务写审计日志。"""
    ch_q = select(Character).where(Character.id == character_id)
    ch = (await db.execute(ch_q)).scalar_one_or_none()
    if ch is None:
        raise NotFoundException("角色卡不存在", details={"character_id": str(character_id)})
    if ch.status == "deleted":
        raise BadRequestException("已删除角色卡不可执行审核状态变更")

    prev = cast(s.CharacterStatus, ch.status)
    if payload.action == "approve":
        ch.status = "published"
        if ch.published_at is None:
            ch.published_at = datetime.now(UTC)
    elif payload.action == "ban":
        ch.status = "banned"
    else:
        ch.status = "draft"
    ch.review_note = payload.review_note

    detail = {
        "character_name": ch.name,
        "review_action": payload.action,
        "previous_status": prev,
        "new_status": ch.status,
        "review_note": payload.review_note,
    }
    await _finish_audit(
        db,
        operator=operator,
        action="admin:character:review",
        rtype="character",
        rid=str(ch.id),
        detail=detail,
        request=request,
    )
    return s.AdminCharacterReviewOut(
        id=ch.id,
        name=ch.name,
        previous_status=prev,
        status=cast(s.CharacterStatus, ch.status),
        review_note=ch.review_note,
        published_at=ch.published_at,
        updated_at=ch.updated_at,
    )


# ---------------------------------------------------------------------------
# 二、对话与分支感知只读审计查看器
# ---------------------------------------------------------------------------


async def list_chat_sessions(
    db: AsyncSession,
    *,
    user_id: uuid.UUID | None = None,
    character_id: uuid.UUID | None = None,
    keyword: str | None = None,
    is_archived: bool | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedData[s.AdminChatSessionItemOut]:
    """只读分页查询全站对话会话及分支数、有效消息数聚合。"""
    filters: list[ColumnElement[bool]] = []
    if user_id is not None:
        filters.append(ChatSession.user_id == user_id)
    if character_id is not None:
        filters.append(ChatSession.character_id == character_id)
    if is_archived is not None:
        filters.append(ChatSession.is_archived.is_(is_archived))
    if keyword and keyword.strip():
        pat = _like_pattern(keyword)
        filters.append(
            or_(
                ChatSession.title.ilike(pat, escape="\\"),
                Character.name.ilike(pat, escape="\\"),
                User.email.ilike(pat, escape="\\"),
                UserProfile.username.ilike(pat, escape="\\"),
            )
        )

    cnt_q = (
        select(func.count(ChatSession.id))
        .outerjoin(User, User.id == ChatSession.user_id)
        .outerjoin(UserProfile, UserProfile.user_id == ChatSession.user_id)
        .outerjoin(Character, Character.id == ChatSession.character_id)
        .where(*filters)
    )
    total = int((await db.execute(cnt_q)).scalar_one() or 0)

    b_sq = (
        select(StoryBranch.session_id.label("sid"), func.count(StoryBranch.id).label("bcnt"))
        .group_by(StoryBranch.session_id)
        .subquery()
    )
    m_sq = (
        select(ChatMessage.session_id.label("sid"), func.count(ChatMessage.id).label("mcnt"))
        .where(ChatMessage.is_deleted.is_(False))
        .group_by(ChatMessage.session_id)
        .subquery()
    )
    rows_q = (
        select(
            ChatSession,
            User.email,
            UserProfile.username,
            Character.name,
            func.coalesce(b_sq.c.bcnt, 0),
            func.coalesce(m_sq.c.mcnt, ChatSession.message_count),
        )
        .outerjoin(User, User.id == ChatSession.user_id)
        .outerjoin(UserProfile, UserProfile.user_id == ChatSession.user_id)
        .outerjoin(Character, Character.id == ChatSession.character_id)
        .outerjoin(b_sq, b_sq.c.sid == ChatSession.id)
        .outerjoin(m_sq, m_sq.c.sid == ChatSession.id)
        .where(*filters)
        .order_by(
            ChatSession.last_message_at.desc().nullslast(),
            ChatSession.created_at.desc(),
            ChatSession.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [
        s.AdminChatSessionItemOut(
            id=sess.id,
            user_id=sess.user_id,
            user_email=email,
            username=uname,
            character_id=sess.character_id,
            character_name=cname,
            title=sess.title or "",
            active_branch_id=sess.active_branch_id,
            model_id=sess.model_id,
            preset_id=sess.preset_id,
            branch_count=int(bc or 0),
            message_count=int(mc or 0),
            is_pinned=sess.is_pinned,
            is_archived=sess.is_archived,
            last_message_at=sess.last_message_at,
            created_at=sess.created_at,
            updated_at=sess.updated_at,
        )
        for sess, email, uname, cname, bc, mc in (await db.execute(rows_q)).all()
    ]
    return _page(items, total, page, page_size)


def _walk_dag(start: uuid.UUID | None, by_id: dict[uuid.UUID, ChatMessage]) -> list[ChatMessage]:
    chain: list[ChatMessage] = []
    seen: set[uuid.UUID] = set()
    cur = start
    while cur is not None and cur not in seen and (node := by_id.get(cur)) is not None:
        seen.add(cur)
        chain.append(node)
        cur = node.parent_message_id
    chain.reverse()
    return chain


def _resolve_branch_msgs(
    branch: StoryBranch | None, all_msgs: list[ChatMessage]
) -> list[ChatMessage]:
    if branch is None:
        return all_msgs
    by_id = {m.id: m for m in all_msgs}
    if branch.head_message_id is not None and branch.head_message_id in by_id:
        return _walk_dag(branch.head_message_id, by_id)
    own = [m for m in all_msgs if m.branch_id == branch.id]
    anc_start = own[0].parent_message_id if own else branch.fork_message_id
    anc = _walk_dag(anc_start, by_id)
    seen = {m.id for m in anc}
    return [*anc, *(m for m in own if m.id not in seen)]


async def get_chat_session_transcript(
    db: AsyncSession, session_id: uuid.UUID, *, branch_id: uuid.UUID | None = None
) -> s.AdminChatTranscriptOut:
    """只读查看指定会话分支或活跃分支的完整有序记录、上下文追踪与计费元数据。"""
    sess_q = (
        select(ChatSession, User.email, UserProfile.username, Character.name)
        .outerjoin(User, User.id == ChatSession.user_id)
        .outerjoin(UserProfile, UserProfile.user_id == ChatSession.user_id)
        .outerjoin(Character, Character.id == ChatSession.character_id)
        .where(ChatSession.id == session_id)
    )
    sess_row = (await db.execute(sess_q)).one_or_none()
    if sess_row is None:
        raise NotFoundException("对话会话不存在", details={"session_id": str(session_id)})
    sess, email, uname, cname = sess_row

    branches = list(
        (
            await db.execute(
                select(StoryBranch)
                .where(StoryBranch.session_id == session_id)
                .order_by(StoryBranch.is_default.desc(), StoryBranch.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    bmap = {b.id: b for b in branches}
    selected: StoryBranch | None = None
    if branch_id is not None:
        if (selected := bmap.get(branch_id)) is None:
            raise NotFoundException(
                "指定的剧情分支不属于该会话",
                details={"session_id": str(session_id), "branch_id": str(branch_id)},
            )
    elif sess.active_branch_id is not None and sess.active_branch_id in bmap:
        selected = bmap[sess.active_branch_id]
    elif branches:
        selected = next((b for b in branches if b.is_default), branches[0])

    all_msgs = list(
        (
            await db.execute(
                select(ChatMessage)
                .where(ChatMessage.session_id == session_id, ChatMessage.is_deleted.is_(False))
                .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
            )
        )
        .scalars()
        .all()
    )
    counts = Counter(m.branch_id for m in all_msgs)
    ordered = _resolve_branch_msgs(selected, all_msgs)
    return s.AdminChatTranscriptOut(
        session_id=sess.id,
        user_id=sess.user_id,
        user_email=email,
        username=uname,
        character_id=sess.character_id,
        character_name=cname,
        title=sess.title or "",
        active_branch_id=sess.active_branch_id,
        selected_branch_id=selected.id if selected is not None else None,
        is_archived=sess.is_archived,
        branches=[
            s.AdminStoryBranchOut.model_validate(b).model_copy(
                update={"message_count": counts.get(b.id, 0)}
            )
            for b in branches
        ],
        messages=[s.AdminChatMessageOut.model_validate(m) for m in ordered],
        total_input_tokens=sum(m.input_tokens for m in ordered),
        total_output_tokens=sum(m.output_tokens for m in ordered),
        total_charged_star=sum(m.charged_amount for m in ordered if m.charged_currency == "star"),
        total_charged_moon=sum(m.charged_amount for m in ordered if m.charged_currency == "moon"),
    )


__all__ = [
    "get_character_detail",
    "get_chat_session_transcript",
    "list_characters",
    "list_chat_sessions",
    "review_character",
]
