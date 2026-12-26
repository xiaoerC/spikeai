"""管理后台系统酒馆预设、防 ReDoS 正则沙箱与全站世界书监管服务。

关键不变量:
- 系统级酒馆预设严格限定 ``scope='system'``, 默认预设标记互斥且变更自动递增 ``version``;
- 正则测试沙箱强制在工作线程经 ``regex`` 库以 ``timeout=0.2`` 秒阻断 ReDoS 攻击;
- 全站世界书分页查询的 ``count`` 与 ``items`` 共享过滤条件, 可见性调整自动递增缓存版本号。

Usage:
    from app.services import admin_tavern_service
"""

from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any, Literal

import regex
from fastapi import Request
from sqlalchemy import case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.audit import record_audit_log
from app.core.errors import BadRequestException, NotFoundException
from app.core.response import PaginatedData
from app.models.admin import AdminUser
from app.models.character import Character
from app.models.tavern import TavernPreset
from app.models.user import User, UserProfile
from app.models.world_book import WorldBook, WorldBookEntry
from app.schemas import admin_content as s
from app.schemas.admin_ops import AdminOpsActionAck

REGEX_SANDBOX_TIMEOUT_SECONDS = 0.2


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


# ---------------------------------------------------------------------------
# 一、系统级酒馆预设 CRUD
# ---------------------------------------------------------------------------


async def list_system_presets(
    db: AsyncSession, *, is_active: bool | None = None
) -> list[s.AdminTavernPresetOut]:
    """查询全部系统级酒馆预设 (scope='system')。"""
    filters: list[ColumnElement[bool]] = [TavernPreset.scope == "system"]
    if is_active is not None:
        filters.append(TavernPreset.is_active.is_(is_active))
    stmt = (
        select(TavernPreset)
        .where(*filters)
        .order_by(TavernPreset.is_default.desc(), TavernPreset.updated_at.desc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [s.AdminTavernPresetOut.model_validate(r) for r in rows]


async def create_system_preset(
    db: AsyncSession,
    *,
    operator: AdminUser,
    payload: s.AdminTavernPresetCreateRequest,
    request: Request | None = None,
) -> s.AdminTavernPresetOut:
    """创建系统级酒馆预设; 设为默认时清除其他系统预设默认标记并记录审计。"""
    if payload.is_default:
        await db.execute(
            update(TavernPreset)
            .where(TavernPreset.scope == "system", TavernPreset.is_default.is_(True))
            .values(is_default=False)
        )
    preset = TavernPreset(scope="system", owner_user_id=None, version=1, **payload.model_dump())
    db.add(preset)
    await db.flush()
    await _finish_audit(
        db,
        operator=operator,
        action="admin:tavern:preset:create",
        rtype="tavern_preset",
        rid=str(preset.id),
        request=request,
        detail={"name": preset.name, "is_default": preset.is_default, "version": preset.version},
    )
    return s.AdminTavernPresetOut.model_validate(preset)


async def update_system_preset(
    db: AsyncSession,
    *,
    operator: AdminUser,
    preset_id: uuid.UUID,
    payload: s.AdminTavernPresetUpdateRequest,
    request: Request | None = None,
) -> s.AdminTavernPresetOut:
    """更新系统级酒馆预设: 变更递增 ``version`` 并维护默认标记唯一性。"""
    q = select(TavernPreset).where(TavernPreset.id == preset_id, TavernPreset.scope == "system")
    preset = (await db.execute(q)).scalar_one_or_none()
    if preset is None:
        raise NotFoundException("系统酒馆预设不存在", details={"preset_id": str(preset_id)})
    if payload.is_default is True:
        await db.execute(
            update(TavernPreset)
            .where(
                TavernPreset.scope == "system",
                TavernPreset.id != preset.id,
                TavernPreset.is_default.is_(True),
            )
            .values(is_default=False)
        )
    for field in payload.model_fields_set:
        if (val := getattr(payload, field)) is not None:
            setattr(preset, field, val)
    preset.version += 1
    detail = {
        "name": preset.name,
        "fields": sorted(payload.model_fields_set),
        "version": preset.version,
    }
    await _finish_audit(
        db,
        operator=operator,
        action="admin:tavern:preset:update",
        rtype="tavern_preset",
        rid=str(preset.id),
        request=request,
        detail=detail,
    )
    return s.AdminTavernPresetOut.model_validate(preset)


async def delete_system_preset(
    db: AsyncSession,
    *,
    operator: AdminUser,
    preset_id: uuid.UUID,
    request: Request | None = None,
) -> AdminOpsActionAck:
    """删除系统级酒馆预设并记录审计日志。"""
    q = select(TavernPreset).where(TavernPreset.id == preset_id, TavernPreset.scope == "system")
    preset = (await db.execute(q)).scalar_one_or_none()
    if preset is None:
        raise NotFoundException("系统酒馆预设不存在", details={"preset_id": str(preset_id)})
    name = preset.name
    await db.delete(preset)
    await _finish_audit(
        db,
        operator=operator,
        action="admin:tavern:preset:delete",
        rtype="tavern_preset",
        rid=str(preset_id),
        detail={"name": name},
        request=request,
    )
    return AdminOpsActionAck(affected_id=preset_id, detail=f"系统预设 {name} 已删除")


# ---------------------------------------------------------------------------
# 二、防 ReDoS 正则安全沙箱
# ---------------------------------------------------------------------------


def _run_regex_sandbox_sync(
    pattern: str,
    replacement: str,
    sample_text: str,
    flags: list[Literal["i", "m", "s"]],
) -> tuple[str, int, bool, int]:
    bits = (
        (regex.IGNORECASE if "i" in flags else 0)
        | (regex.MULTILINE if "m" in flags else 0)
        | (regex.DOTALL if "s" in flags else 0)
    )
    try:
        compiled = regex.compile(pattern, flags=bits)
    except regex.error as exc:
        raise BadRequestException(f"正则表达式语法错误: {exc}") from exc
    started = time.perf_counter()
    try:
        output, count = compiled.subn(
            replacement, sample_text, timeout=REGEX_SANDBOX_TIMEOUT_SECONDS
        )
    except TimeoutError:
        return sample_text, 0, True, max(0, int((time.perf_counter() - started) * 1000))
    return str(output), int(count), False, max(0, int((time.perf_counter() - started) * 1000))


async def test_regex_sandbox(payload: s.AdminRegexSandboxRequest) -> s.AdminRegexSandboxOut:
    """使用 ``regex`` 库强制 ``0.2s`` 超时安全沙箱测试正则替换规则。"""
    output, count, timed_out, elapsed_ms = await asyncio.to_thread(
        _run_regex_sandbox_sync,
        payload.pattern,
        payload.replacement,
        payload.sample_text,
        payload.flags,
    )
    detail = (
        f"正则执行超时 (超过 {REGEX_SANDBOX_TIMEOUT_SECONDS}s 安全阈值), 已阻断潜在 ReDoS 风险"
        if timed_out
        else f"匹配完成, 共命中并替换 {count} 处"
    )
    return s.AdminRegexSandboxOut(
        matched_count=count,
        output_text=output,
        timed_out=timed_out,
        elapsed_ms=elapsed_ms,
        detail=detail,
    )


# ---------------------------------------------------------------------------
# 三、全站单轨世界书合规监管
# ---------------------------------------------------------------------------


async def list_worldbooks(
    db: AsyncSession,
    *,
    keyword: str | None = None,
    is_public: bool | None = None,
    owner_user_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedData[s.AdminWorldBookItemOut]:
    """分页查询全站单轨世界书及词条/向量化统计 (count 与列表共享过滤条件)。"""
    filters: list[ColumnElement[bool]] = []
    if keyword and keyword.strip():
        pat = _like_pattern(keyword)
        filters.append(
            or_(
                WorldBook.name.ilike(pat, escape="\\"),
                WorldBook.description.ilike(pat, escape="\\"),
                User.email.ilike(pat, escape="\\"),
                UserProfile.username.ilike(pat, escape="\\"),
            )
        )
    if is_public is not None:
        filters.append(WorldBook.is_public.is_(is_public))
    if owner_user_id is not None:
        filters.append(WorldBook.owner_user_id == owner_user_id)

    cnt_q = (
        select(func.count(WorldBook.id))
        .outerjoin(User, User.id == WorldBook.owner_user_id)
        .outerjoin(UserProfile, UserProfile.user_id == WorldBook.owner_user_id)
        .where(*filters)
    )
    total = int((await db.execute(cnt_q)).scalar_one() or 0)
    e_sq = (
        select(
            WorldBookEntry.world_book_id.label("wbid"),
            func.count(WorldBookEntry.id).label("ecnt"),
            func.coalesce(
                func.sum(case((WorldBookEntry.enabled.is_(True), 1), else_=0)), 0
            ).label("encnt"),
            func.coalesce(
                func.sum(case((WorldBookEntry.embedding.is_not(None), 1), else_=0)), 0
            ).label("emcnt"),
            func.coalesce(func.sum(WorldBookEntry.token_count), 0).label("toks"),
        )
        .group_by(WorldBookEntry.world_book_id)
        .subquery()
    )
    rows_q = (
        select(
            WorldBook,
            User.email,
            UserProfile.username,
            Character.name,
            func.coalesce(e_sq.c.ecnt, 0),
            func.coalesce(e_sq.c.encnt, 0),
            func.coalesce(e_sq.c.emcnt, 0),
            func.coalesce(e_sq.c.toks, 0),
        )
        .outerjoin(User, User.id == WorldBook.owner_user_id)
        .outerjoin(UserProfile, UserProfile.user_id == WorldBook.owner_user_id)
        .outerjoin(Character, Character.id == WorldBook.character_id)
        .outerjoin(e_sq, e_sq.c.wbid == WorldBook.id)
        .where(*filters)
        .order_by(WorldBook.updated_at.desc(), WorldBook.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [
        s.AdminWorldBookItemOut.model_validate(wb).model_copy(
            update={
                "owner_email": email,
                "owner_username": uname,
                "character_name": cname,
                "entry_count": int(ec or 0),
                "enabled_entry_count": int(enc or 0),
                "embedded_entry_count": int(emc or 0),
                "total_tokens": int(toks or 0),
            }
        )
        for wb, email, uname, cname, ec, enc, emc, toks in (await db.execute(rows_q)).all()
    ]
    return _page(items, total, page, page_size)


async def update_worldbook_visibility(
    db: AsyncSession,
    *,
    operator: AdminUser,
    worldbook_id: uuid.UUID,
    payload: s.AdminWorldBookVisibilityRequest,
    request: Request | None = None,
) -> s.AdminWorldBookVisibilityOut:
    """调整全站世界书公开状态并递增自动机缓存版本号、写入审计日志。"""
    wb_q = select(WorldBook).where(WorldBook.id == worldbook_id)
    wb = (await db.execute(wb_q)).scalar_one_or_none()
    if wb is None:
        raise NotFoundException("世界书不存在", details={"worldbook_id": str(worldbook_id)})
    prev_public = wb.is_public
    wb.is_public = payload.is_public
    wb.version += 1
    detail = {
        "name": wb.name,
        "previous_is_public": prev_public,
        "is_public": wb.is_public,
        "version": wb.version,
        "reason": payload.reason,
    }
    await _finish_audit(
        db,
        operator=operator,
        action="admin:tavern:worldbook:visibility",
        rtype="world_book",
        rid=str(wb.id),
        detail=detail,
        request=request,
    )
    return s.AdminWorldBookVisibilityOut(
        id=wb.id,
        name=wb.name,
        previous_is_public=prev_public,
        is_public=wb.is_public,
        version=wb.version,
        updated_at=wb.updated_at,
    )


__all__ = [
    "REGEX_SANDBOX_TIMEOUT_SECONDS",
    "create_system_preset",
    "delete_system_preset",
    "list_system_presets",
    "list_worldbooks",
    "test_regex_sandbox",
    "update_system_preset",
    "update_worldbook_visibility",
]
