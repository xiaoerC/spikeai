"""世界书四步混合召回引擎 (权限隔离 + 常驻 + Aho-Corasick + pgvector 语义降级)。

强约束:
1. 严禁越权加载非本人私有世界书或无关角色的专属世界书;
2. 语义向量缺失、维度不符或 pgvector 查询异常时记录结构化警告并平滑降级;
3. 合并去重严格遵循 ``constant > keyword > semantic`` 优先级与 ``insertion_order`` 升序,
   按 Token 预算贪心装入并统计 ``truncated_count``。

Usage:
    from app.services.worldbook.retriever import (
        WorldBookHit,
        WorldBookRecallResult,
        recall_worldbooks,
    )
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from typing import Any, Final, cast

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.world_book import WORLDBOOK_EMBEDDING_DIM, WorldBook, WorldBookEntry
from app.schemas.world_book import RecallSource, WorldBookHit, WorldBookRecallResult
from app.services.worldbook.scanner import estimate_token_count, scan_worldbook_entries

logger = logging.getLogger(__name__)

DEFAULT_TOKEN_BUDGET: Final[int] = 2048
SEMANTIC_TOP_K: Final[int] = 12
SEMANTIC_MAX_DISTANCE: Final[float] = 0.35

_SOURCE_PRIORITY: Final[dict[RecallSource, int]] = {
    "constant": 0,
    "keyword": 1,
    "semantic": 2,
}


def _is_worldbook_authorized(
    book: WorldBook,
    *,
    user_id: uuid.UUID,
    character_id: uuid.UUID | None,
) -> bool:
    """校验世界书是否满足当前用户与目标角色的防越权访问边界。"""
    if book.owner_user_id == user_id:
        return True
    if not book.is_public:
        return False
    return book.character_id is None or (
        character_id is not None and book.character_id == character_id
    )


async def _load_authorized_worldbooks(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    character_id: uuid.UUID | None,
    mounted_worldbook_ids: Sequence[uuid.UUID],
) -> list[WorldBook]:
    """按挂载集/角色绑定范围与防 Prompt Injection 权限条件加载世界书及词条。"""
    mounted_ids = list(dict.fromkeys(mounted_worldbook_ids))
    if not mounted_ids and character_id is None:
        return []

    if mounted_ids and character_id is not None:
        scope_cond = or_(
            WorldBook.id.in_(mounted_ids),
            WorldBook.character_id == character_id,
        )
    elif mounted_ids:
        scope_cond = WorldBook.id.in_(mounted_ids)
    else:
        scope_cond = WorldBook.character_id == character_id

    public_char_cond = (
        WorldBook.character_id.is_(None)
        if character_id is None
        else or_(
            WorldBook.character_id.is_(None),
            WorldBook.character_id == character_id,
        )
    )
    auth_cond = or_(
        WorldBook.owner_user_id == user_id,
        and_(WorldBook.is_public.is_(True), public_char_cond),
    )

    stmt = (
        select(WorldBook)
        .options(selectinload(WorldBook.entries))
        .where(scope_cond, auth_cond)
        .order_by(WorldBook.created_at.asc(), WorldBook.id.asc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [
        book
        for book in rows
        if _is_worldbook_authorized(book, user_id=user_id, character_id=character_id)
    ]


def _entry_to_hit(
    entry: WorldBookEntry,
    *,
    source: RecallSource,
    score: float,
) -> WorldBookHit:
    """将 ORM 词条实体装配为标准召回命中快照。"""
    token_count = (
        entry.token_count if entry.token_count > 0 else estimate_token_count(entry.content)
    )
    return WorldBookHit(
        entry_id=entry.id,
        world_book_id=entry.world_book_id,
        title=entry.title,
        content=entry.content,
        position=entry.position,
        depth=entry.depth,
        insertion_order=entry.insertion_order,
        source=source,
        score=max(0.0, min(1.0, score)),
        token_count=token_count,
    )


async def _search_semantic_hits(
    db: AsyncSession,
    *,
    authorized_book_ids: list[uuid.UUID],
    query_embedding: list[float] | None,
) -> tuple[list[WorldBookHit], bool, str]:
    """执行 pgvector HNSW 余弦相似度检索; 缺失向量、维度非法或 DB 异常时平滑降级。"""
    if not query_embedding:
        return [], True, "query_embedding_missing"

    if len(query_embedding) != WORLDBOOK_EMBEDDING_DIM:
        logger.warning(
            "世界书语义查询向量维度不匹配, 平滑降级为常驻+关键词召回: got=%d expected=%d books=%s",
            len(query_embedding),
            WORLDBOOK_EMBEDDING_DIM,
            [str(bid) for bid in authorized_book_ids],
        )
        return [], True, f"invalid_embedding_dim:{len(query_embedding)}"

    try:
        embedding_col: Any = WorldBookEntry.embedding
        distance_expr = embedding_col.cosine_distance(query_embedding)
        stmt = (
            select(WorldBookEntry, distance_expr.label("distance"))
            .where(
                WorldBookEntry.world_book_id.in_(authorized_book_ids),
                WorldBookEntry.enabled.is_(True),
                WorldBookEntry.embedding.is_not(None),
                distance_expr <= SEMANTIC_MAX_DISTANCE,
            )
            .order_by(distance_expr.asc())
            .limit(SEMANTIC_TOP_K)
        )
        rows = (await db.execute(stmt)).all()
    except (SQLAlchemyError, OSError, TimeoutError, ValueError, TypeError, RuntimeError) as exc:
        logger.warning(
            "世界书 pgvector 语义检索异常, 平滑降级为常驻+关键词召回: books=%s err=%s",
            [str(bid) for bid in authorized_book_ids],
            exc,
        )
        return [], True, f"semantic_query_error:{type(exc).__name__}"

    allowed_ids = set(authorized_book_ids)
    hits: list[WorldBookHit] = []
    for row in rows:
        entry = cast(WorldBookEntry, row[0])
        distance = float(row[1])
        if entry.world_book_id not in allowed_ids or not entry.enabled:
            continue
        similarity = max(0.0, min(1.0, 1.0 - distance))
        hits.append(_entry_to_hit(entry, source="semantic", score=similarity))
    return hits, False, ""


def _merge_and_truncate(
    candidates: Sequence[WorldBookHit],
    *,
    effective_budget: int,
) -> tuple[list[WorldBookHit], int]:
    """按 ``constant > keyword > semantic`` 去重排序, 并按 Token 预算贪心装入。"""
    deduped: dict[uuid.UUID, WorldBookHit] = {}
    for hit in candidates:
        existing = deduped.get(hit.entry_id)
        if existing is None:
            deduped[hit.entry_id] = hit
            continue
        new_rank = (_SOURCE_PRIORITY[hit.source], -hit.score)
        old_rank = (_SOURCE_PRIORITY[existing.source], -existing.score)
        if new_rank < old_rank:
            deduped[hit.entry_id] = hit

    ordered = sorted(
        deduped.values(),
        key=lambda h: (
            _SOURCE_PRIORITY[h.source],
            h.insertion_order,
            -h.score,
            str(h.entry_id),
        ),
    )

    selected: list[WorldBookHit] = []
    used_tokens = 0
    truncated_count = 0
    budget = max(0, effective_budget)

    for hit in ordered:
        cost = max(0, hit.token_count)
        if used_tokens + cost <= budget:
            selected.append(hit)
            used_tokens += cost
        else:
            truncated_count += 1

    return selected, truncated_count


async def recall_worldbooks(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    character_id: uuid.UUID | None,
    mounted_worldbook_ids: Sequence[uuid.UUID],
    recent_texts: Sequence[str],
    query_embedding: list[float] | None = None,
    token_budget: int | None = None,
) -> WorldBookRecallResult:
    """执行四步混合世界书召回并返回命中列表、截断统计与降级元信息。"""
    authorized_books = await _load_authorized_worldbooks(
        db,
        user_id=user_id,
        character_id=character_id,
        mounted_worldbook_ids=mounted_worldbook_ids,
    )
    if not authorized_books:
        return WorldBookRecallResult(
            hits=[],
            hit_worldbook_ids=[],
            hit_entry_ids=[],
            truncated_count=0,
            degraded_semantic=False,
            degrade_reason="",
        )

    candidates: list[WorldBookHit] = []

    # Step A: 收集所有已启用且常驻注入的词条
    for book in authorized_books:
        for entry in book.entries:
            if entry.enabled and entry.constant:
                candidates.append(_entry_to_hit(entry, source="constant", score=1.0))

    # Step B: Aho-Corasick 关键词扫描 + selective 二级逻辑 + 受控递归扫描
    for book in authorized_books:
        keyword_matches = scan_worldbook_entries(book, recent_texts)
        for match in keyword_matches:
            snap = match.entry
            candidates.append(
                WorldBookHit(
                    entry_id=snap.entry_id,
                    world_book_id=snap.world_book_id,
                    title=snap.title,
                    content=snap.content,
                    position=snap.position,
                    depth=snap.depth,
                    insertion_order=snap.insertion_order,
                    source="keyword",
                    score=match.score,
                    token_count=snap.token_count,
                )
            )

    # Step C: pgvector HNSW 语义增强 (异常或无向量时平滑降级)
    authorized_book_ids = [book.id for book in authorized_books]
    semantic_hits, degraded_semantic, degrade_reason = await _search_semantic_hits(
        db,
        authorized_book_ids=authorized_book_ids,
        query_embedding=query_embedding,
    )
    candidates.extend(semantic_hits)

    # Step D: 合并去重、按优先级与 insertion_order 排序并执行 Token 预算截断
    effective_budget = (
        token_budget
        if token_budget is not None
        else max((book.token_budget for book in authorized_books), default=DEFAULT_TOKEN_BUDGET)
    )
    selected, truncated_count = _merge_and_truncate(
        candidates,
        effective_budget=effective_budget,
    )

    hit_worldbook_ids = list(dict.fromkeys(str(h.world_book_id) for h in selected))
    hit_entry_ids = [str(h.entry_id) for h in selected]
    return WorldBookRecallResult(
        hits=selected,
        hit_worldbook_ids=hit_worldbook_ids,
        hit_entry_ids=hit_entry_ids,
        truncated_count=truncated_count,
        degraded_semantic=degraded_semantic,
        degrade_reason=degrade_reason,
    )


__all__ = [
    "DEFAULT_TOKEN_BUDGET",
    "SEMANTIC_MAX_DISTANCE",
    "SEMANTIC_TOP_K",
    "WorldBookHit",
    "WorldBookRecallResult",
    "recall_worldbooks",
]
