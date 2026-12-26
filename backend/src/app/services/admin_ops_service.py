"""管理后台运营总览与 C 端用户治理服务。

安全与工程边界:
- 仪表盘指标全部源自实时 SQL 聚合, 严禁硬编码假数据;
- C 端用户分页查询的 ``count`` 与 ``items`` 严格共享同一份过滤条件;
- C 端账号禁用强制递增 ``token_version`` 并吊销未过期 C 端刷新令牌, 同事务写入审计日志。

Usage:
    from app.services import admin_ops_service
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal, cast

from fastapi import Request
from sqlalchemy import Date, case, func, or_, select, update
from sqlalchemy import cast as sa_cast
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.sql.elements import ColumnElement

from app.core.audit import record_audit_log
from app.core.errors import BadRequestException, NotFoundException
from app.core.response import PaginatedData
from app.core.security import CLIENT_AUDIENCE
from app.models.admin import AdminUser
from app.models.character import Character
from app.models.chat import ChatMessage, ChatSession
from app.models.llm import LLMModel, LLMProvider
from app.models.user import RefreshToken, User, UserProfile, UserWallet, WalletTransaction
from app.schemas import admin_ops as s

_TREND_DAYS = 7


def _day_str(value: object) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]


def _like_pattern(keyword: str) -> str:
    escaped = keyword.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _page[T](items: list[T], total: int, page: int, page_size: int) -> PaginatedData[T]:
    offset = (page - 1) * page_size
    return PaginatedData[T](
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        has_more=(offset + len(items)) < total,
    )


async def _finish_audit(
    db: AsyncSession,
    *,
    operator: AdminUser,
    action: str,
    rtype: str,
    rid: str,
    detail: dict[str, Any],
    request: Request | None,
    status: Literal["success", "denied", "failed"] = "success",
) -> None:
    """刷新当前会话变更、写入脱敏审计日志并原子提交事务。"""
    await db.flush()
    await record_audit_log(
        db,
        actor_type="admin",
        actor_id=operator.id,
        actor_name=operator.username,
        action=action,
        resource_type=rtype,
        resource_id=rid,
        status=status,
        detail=detail,
        request=request,
    )
    await db.commit()


# ---------------------------------------------------------------------------
# 一、运营仪表盘实时 SQL 聚合
# ---------------------------------------------------------------------------


async def get_dashboard_overview(db: AsyncSession) -> s.AdminDashboardOverviewOut:
    """通过真实 SQL 聚合全站用户、角色、会话、双币流通、在线渠道与近 7 日趋势指标。"""
    now = datetime.now(UTC)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    since = today_start - timedelta(days=_TREND_DAYS - 1)

    user_row = (
        await db.execute(
            select(
                func.count(User.id),
                func.coalesce(func.sum(case((User.created_at >= today_start, 1), else_=0)), 0),
            )
        )
    ).one()
    char_rows = (
        await db.execute(
            select(Character.status, func.count(Character.id)).group_by(Character.status)
        )
    ).all()
    char_map = {str(st): int(cnt or 0) for st, cnt in char_rows}

    total_sessions = int((await db.execute(select(func.count(ChatSession.id)))).scalar_one() or 0)
    total_messages = int(
        (
            await db.execute(
                select(func.count(ChatMessage.id)).where(ChatMessage.is_deleted.is_(False))
            )
        ).scalar_one()
        or 0
    )
    wallet_row = (
        await db.execute(
            select(
                func.coalesce(func.sum(UserWallet.star_coins), 0),
                func.coalesce(func.sum(UserWallet.moon_gems), 0),
            )
        )
    ).one()
    active_providers = int(
        (
            await db.execute(
                select(func.count(LLMProvider.id)).where(LLMProvider.is_active.is_(True))
            )
        ).scalar_one()
        or 0
    )
    enabled_models = int(
        (
            await db.execute(select(func.count(LLMModel.id)).where(LLMModel.is_enabled.is_(True)))
        ).scalar_one()
        or 0
    )

    u_day = sa_cast(func.timezone("UTC", User.created_at), Date)
    u_rows = (
        await db.execute(
            select(u_day, func.count(User.id)).where(User.created_at >= since).group_by(u_day)
        )
    ).all()
    user_by_day = {_day_str(d): int(c or 0) for d, c in u_rows}

    m_day = sa_cast(func.timezone("UTC", ChatMessage.created_at), Date)
    m_rows = (
        await db.execute(
            select(m_day, func.count(ChatMessage.id))
            .where(ChatMessage.is_deleted.is_(False), ChatMessage.created_at >= since)
            .group_by(m_day)
        )
    ).all()
    msg_by_day = {_day_str(d): int(c or 0) for d, c in m_rows}

    t_day = sa_cast(func.timezone("UTC", WalletTransaction.created_at), Date)
    t_rows = (
        await db.execute(
            select(
                t_day,
                WalletTransaction.currency,
                func.coalesce(func.sum(func.abs(WalletTransaction.amount)), 0),
            )
            .where(WalletTransaction.created_at >= since)
            .group_by(t_day, WalletTransaction.currency)
        )
    ).all()
    star_by_day: dict[str, int] = {}
    moon_by_day: dict[str, int] = {}
    for raw_day, currency, vol in t_rows:
        key = _day_str(raw_day)
        if currency == "star":
            star_by_day[key] = int(vol or 0)
        elif currency == "moon":
            moon_by_day[key] = int(vol or 0)

    trend_7d = [
        s.DashboardTrendPoint(
            day=(day_key := (since.date() + timedelta(days=i)).isoformat()),
            new_users=user_by_day.get(day_key, 0),
            chat_messages=msg_by_day.get(day_key, 0),
            star_volume=star_by_day.get(day_key, 0),
            moon_volume=moon_by_day.get(day_key, 0),
        )
        for i in range(_TREND_DAYS)
    ]
    return s.AdminDashboardOverviewOut(
        total_users=int(user_row[0] or 0),
        today_new_users=int(user_row[1] or 0),
        published_characters=char_map.get("published", 0),
        draft_characters=char_map.get("draft", 0),
        banned_characters=char_map.get("banned", 0),
        total_chat_sessions=total_sessions,
        total_chat_messages=total_messages,
        total_star_coins_circulation=int(wallet_row[0] or 0),
        total_moon_gems_circulation=int(wallet_row[1] or 0),
        active_llm_providers=active_providers,
        enabled_llm_models=enabled_models,
        trend_7d=trend_7d,
        generated_at=now,
    )


# ---------------------------------------------------------------------------
# 二、C 端用户治理
# ---------------------------------------------------------------------------


def _c_user_to_item(
    user: User, profile: UserProfile | None, wallet: UserWallet | None
) -> s.AdminCUserItemOut:
    return s.AdminCUserItemOut(
        id=user.id,
        email=user.email,
        username=profile.username if profile is not None else "",
        avatar_url=profile.avatar_url if profile is not None else "",
        status=cast(s.CUserStatus, user.status),
        token_version=user.token_version,
        vip_level=profile.vip_level if profile is not None else 0,
        player_level=profile.player_level if profile is not None else 1,
        creator_level=profile.creator_level if profile is not None else 1,
        star_coins=wallet.star_coins if wallet is not None else 0,
        moon_gems=wallet.moon_gems if wallet is not None else 0,
        invite_code=user.invite_code,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


async def list_c_users(
    db: AsyncSession,
    *,
    keyword: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedData[s.AdminCUserItemOut]:
    """分页筛选 C 端用户 (count 与列表共享同一份过滤条件与资料关联)。"""
    filters: list[ColumnElement[bool]] = []
    if keyword and keyword.strip():
        pat = _like_pattern(keyword)
        filters.append(
            or_(User.email.ilike(pat, escape="\\"), UserProfile.username.ilike(pat, escape="\\"))
        )
    if status and status.strip():
        filters.append(User.status == status.strip())

    cnt_q = (
        select(func.count(User.id))
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .where(*filters)
    )
    total = int((await db.execute(cnt_q)).scalar_one() or 0)
    rows_q = (
        select(User, UserProfile, UserWallet)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .outerjoin(UserWallet, UserWallet.user_id == User.id)
        .where(*filters)
        .order_by(User.created_at.desc(), User.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [_c_user_to_item(u, p, w) for u, p, w in (await db.execute(rows_q)).all()]
    return _page(items, total, page, page_size)


async def get_c_user_detail(db: AsyncSession, user_id: uuid.UUID) -> s.AdminCUserDetailOut:
    """查看 C 端用户完整档案、双币余额与创作/会话统计。"""
    stmt = (
        select(User)
        .options(selectinload(User.profile), selectinload(User.wallet))
        .where(User.id == user_id)
    )
    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None:
        raise NotFoundException("C 端用户不存在", details={"user_id": str(user_id)})
    char_cnt = int(
        (
            await db.execute(
                select(func.count(Character.id)).where(
                    Character.creator_id == user_id, Character.status != "deleted"
                )
            )
        ).scalar_one()
        or 0
    )
    sess_cnt = int(
        (
            await db.execute(
                select(func.count(ChatSession.id)).where(ChatSession.user_id == user_id)
            )
        ).scalar_one()
        or 0
    )
    p, w = user.profile, user.wallet
    return s.AdminCUserDetailOut(
        **_c_user_to_item(user, p, w).model_dump(),
        bio=p.bio if p is not None else "",
        player_xp=p.player_xp if p is not None else 0,
        creator_xp=p.creator_xp if p is not None else 0,
        badges=list(p.badges) if p is not None else [],
        invited_by_id=user.invited_by_id,
        wallet_version=w.version if w is not None else 0,
        character_count=char_cnt,
        chat_session_count=sess_cnt,
    )


async def update_c_user_status(
    db: AsyncSession,
    *,
    operator: AdminUser,
    user_id: uuid.UUID,
    payload: s.AdminCUserStatusUpdateRequest,
    request: Request | None = None,
) -> s.AdminCUserStatusOut:
    """启用/禁用 C 端用户; 禁用时递增 ``token_version`` 并吊销未过期 C 端刷新令牌。"""
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise NotFoundException("C 端用户不存在", details={"user_id": str(user_id)})
    if user.status == "deleted":
        raise BadRequestException("已注销用户不可变更账号状态")

    prev_status = cast(s.CUserStatus, user.status)
    user.status = payload.status
    revoked = False
    if payload.status == "disabled":
        user.token_version += 1
        revoked = True
        now = datetime.now(UTC)
        await db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.subject_id == user.id,
                RefreshToken.audience == CLIENT_AUDIENCE,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > now,
            )
            .values(revoked_at=now)
        )
    detail = {
        "email": user.email,
        "previous_status": prev_status,
        "new_status": user.status,
        "token_version": user.token_version,
        "sessions_revoked": revoked,
        "reason": payload.reason,
    }
    await _finish_audit(
        db,
        operator=operator,
        action="admin:user:status_update",
        rtype="user",
        rid=str(user.id),
        detail=detail,
        request=request,
    )
    return s.AdminCUserStatusOut(
        id=user.id,
        email=user.email,
        previous_status=prev_status,
        status=cast(s.CUserStatus, user.status),
        token_version=user.token_version,
        sessions_revoked=revoked,
        updated_at=user.updated_at,
    )


__all__ = [
    "get_c_user_detail",
    "get_dashboard_overview",
    "list_c_users",
    "update_c_user_status",
]
