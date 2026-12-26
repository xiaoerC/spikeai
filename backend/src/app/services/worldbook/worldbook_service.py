"""单轨世界书与词条 CRUD、SillyTavern JSON 双向导入导出及调试召回领域服务。

词条增删改统一维护正文 SHA-256 摘要、Token 估算与正文变化清空待重算向量,
并单调递增 ``WorldBook.version`` 触发 Aho-Corasick 自动机 LRU 缓存失效。

Usage:
    from app.services.worldbook.worldbook_service import WorldBookService
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Final, cast

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import (
    BadRequestException,
    ForbiddenException,
    NotFoundException,
    UnauthorizedException,
)
from app.core.response import PaginatedData
from app.models.character import Character
from app.models.world_book import WorldBook, WorldBookEntry
from app.schemas.world_book import (
    EntryPosition,
    SelectiveLogic,
    WorldBookCreateRequest,
    WorldBookDeleteData,
    WorldBookDetailData,
    WorldBookEntryCreateRequest,
    WorldBookEntryData,
    WorldBookEntryUpdateRequest,
    WorldBookExportData,
    WorldBookExportEntryData,
    WorldBookImportRequest,
    WorldBookRecallResult,
    WorldBookScope,
    WorldBookSummaryData,
    WorldBookTestRecallRequest,
    WorldBookUpdateRequest,
    normalize_keyword_list,
)
from app.services.worldbook.retriever import recall_worldbooks
from app.services.worldbook.scanner import (
    compute_content_digest,
    estimate_token_count,
    invalidate_worldbook_cache,
)

_ST_INT_TO_LOGIC: Final[dict[int, SelectiveLogic]] = {
    0: "and_any", 1: "not_all", 2: "not_any", 3: "and_all",
}
_LOGIC_TO_ST_INT: Final[dict[SelectiveLogic, int]] = {
    "and_any": 0, "not_all": 1, "not_any": 2, "and_all": 3,
}
_ST_INT_TO_POS: Final[dict[int, EntryPosition]] = {
    0: "before_char", 1: "after_char", 2: "before_an", 3: "after_an", 4: "at_depth",
}
_VALID_LOGICS: Final[frozenset[str]] = frozenset(_LOGIC_TO_ST_INT)
_VALID_POS: Final[frozenset[str]] = frozenset(_ST_INT_TO_POS.values())
_MAX_IMPORT_ENTRIES: Final[int] = 1000
_BOOK_UPDATABLE_FIELDS: Final[tuple[str, ...]] = (
    "name", "description", "is_public", "scan_depth",
    "token_budget", "recursive_scan", "max_recursion_depth",
)
_ENTRY_SIMPLE_FIELDS: Final[tuple[str, ...]] = (
    "title", "selective", "selective_logic", "constant",
    "enabled", "insertion_order", "position", "depth",
)


def _as_logic(raw: object) -> SelectiveLogic:
    """将 SillyTavern 整型码或字符串规整为受控 ``SelectiveLogic``。"""
    if isinstance(raw, bool):
        return "and_any"
    if isinstance(raw, int):
        return _ST_INT_TO_LOGIC.get(raw, "and_any")
    if isinstance(raw, str):
        cleaned = raw.strip().lower().replace("-", "_").replace(" ", "_")
        if cleaned in _VALID_LOGICS:
            return cast(SelectiveLogic, cleaned)
        if cleaned.isdigit():
            return _ST_INT_TO_LOGIC.get(int(cleaned), "and_any")
    return "and_any"


def _as_position(raw: object) -> EntryPosition:
    """将 SillyTavern 整型位置码或字符串规整为受控 ``EntryPosition``。"""
    if isinstance(raw, bool):
        return "before_char"
    if isinstance(raw, int):
        return _ST_INT_TO_POS.get(raw, "before_char")
    if isinstance(raw, str):
        cleaned = raw.strip().lower().replace("-", "_").replace(" ", "_")
        if cleaned in _VALID_POS:
            return cast(EntryPosition, cleaned)
        if cleaned.isdigit():
            return _ST_INT_TO_POS.get(int(cleaned), "before_char")
    return "before_char"


def _clamp_int(raw: object, *, default: int, lo: int, hi: int) -> int:
    """安全解析整数并钳制在 ``[lo, hi]`` 闭区间。"""
    if isinstance(raw, bool):
        return default
    if isinstance(raw, (int, float)):
        return max(lo, min(hi, int(raw)))
    if isinstance(raw, str):
        try:
            return max(lo, min(hi, int(raw.strip())))
        except ValueError:
            return default
    return default


def _build_entry_data(entry: WorldBookEntry) -> WorldBookEntryData:
    """将词条 ORM 实例转换为强类型响应模型 (不泄漏 1536 维浮点向量)。"""
    return WorldBookEntryData(
        id=entry.id, world_book_id=entry.world_book_id, title=entry.title,
        keys=list(entry.keys or []), secondary_keys=list(entry.secondary_keys or []),
        selective=entry.selective, selective_logic=_as_logic(entry.selective_logic),
        content=entry.content, content_digest=entry.content_digest, constant=entry.constant,
        enabled=entry.enabled, insertion_order=entry.insertion_order,
        position=_as_position(entry.position), depth=entry.depth, token_count=entry.token_count,
        has_embedding=entry.embedding is not None,
        created_at=entry.created_at, updated_at=entry.updated_at,
    )


def _book_common_fields(book: WorldBook, *, entry_count: int) -> dict[str, Any]:
    """提取世界书摘要与详情共享字段字典。"""
    return {
        "id": book.id, "owner_user_id": book.owner_user_id, "character_id": book.character_id,
        "name": book.name, "description": book.description, "is_public": book.is_public,
        "scan_depth": book.scan_depth, "token_budget": book.token_budget,
        "recursive_scan": book.recursive_scan, "max_recursion_depth": book.max_recursion_depth,
        "version": book.version, "entry_count": entry_count,
        "created_at": book.created_at, "updated_at": book.updated_at,
    }


def _build_detail_data(book: WorldBook) -> WorldBookDetailData:
    """将预加载词条的世界书 ORM 实例转换为详情模型。"""
    ordered = sorted(book.entries, key=lambda e: (e.insertion_order, e.created_at, str(e.id)))
    entries = [_build_entry_data(e) for e in ordered]
    return WorldBookDetailData(
        **_book_common_fields(book, entry_count=len(entries)),
        entries=entries,
    )


async def _ensure_character_owned(
    db: AsyncSession, *, character_id: uuid.UUID, owner_user_id: uuid.UUID
) -> None:
    """校验待绑定角色卡存在、未删除且归属当前用户。"""
    stmt = select(Character).where(Character.id == character_id, Character.status != "deleted")
    if (character := (await db.execute(stmt)).scalar_one_or_none()) is None:
        raise NotFoundException("绑定的角色卡不存在", details={"character_id": str(character_id)})
    if character.creator_id != owner_user_id:
        raise ForbiddenException("仅可绑定本人创建的角色卡")


async def _load_book(
    db: AsyncSession, worldbook_id: uuid.UUID, *, with_entries: bool = False
) -> WorldBook:
    """按主键查询世界书 (可选预加载词条), 不存在时抛出 404。"""
    stmt = select(WorldBook).where(WorldBook.id == worldbook_id)
    if with_entries:
        stmt = stmt.options(selectinload(WorldBook.entries))
    if (book := (await db.execute(stmt)).scalar_one_or_none()) is None:
        raise NotFoundException("世界书不存在", details={"worldbook_id": str(worldbook_id)})
    return book


async def _load_owned_book_and_entry(
    db: AsyncSession, *, worldbook_id: uuid.UUID, entry_id: uuid.UUID, owner_user_id: uuid.UUID
) -> tuple[WorldBook, WorldBookEntry]:
    """校验世界书所有权并加载归属该书的目标词条。"""
    book = await _load_book(db, worldbook_id, with_entries=False)
    if book.owner_user_id != owner_user_id:
        raise ForbiddenException("仅世界书所有者可执行此操作")
    stmt = select(WorldBookEntry).where(
        WorldBookEntry.id == entry_id, WorldBookEntry.world_book_id == book.id
    )
    if (entry := (await db.execute(stmt)).scalar_one_or_none()) is None:
        raise NotFoundException("世界书词条不存在", details={"entry_id": str(entry_id)})
    return book, entry


def _assert_can_read(book: WorldBook, current_user_id: uuid.UUID | None) -> None:
    """校验读权限 (防 IDOR): 私有世界书仅所有者可读。"""
    if not book.is_public and book.owner_user_id != current_user_id:
        raise ForbiddenException("无权访问该私有世界书")


def _iter_raw_st_entries(
    raw_entries: list[dict[str, Any]] | dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """展开 SillyTavern 字典型或数组型 ``entries`` 并按数值/字典序稳定排序。"""
    if isinstance(raw_entries, list):
        return [item for item in raw_entries if isinstance(item, dict)]

    def _sort_key(pair: tuple[str, dict[str, Any]]) -> tuple[int, int, str]:
        key = pair[0].strip()
        return (0, int(key), key) if key.isdigit() else (1, 0, key)

    return [v for _, v in sorted(raw_entries.items(), key=_sort_key) if isinstance(v, dict)]


def _parse_st_entry(
    world_book_id: uuid.UUID, raw: dict[str, Any], now: datetime
) -> WorldBookEntry | None:
    """将单条 SillyTavern 词条字典规整为 ORM ``WorldBookEntry`` 实例。"""
    content = str(raw.get("content", ""))
    keys = normalize_keyword_list(raw.get("keys") if "keys" in raw else raw.get("key"))
    secondary = normalize_keyword_list(
        raw.get("secondary_keys") if "secondary_keys" in raw else raw.get("keysecondary")
    )
    if not content.strip() and not keys:
        return None
    title = str(raw.get("comment") or raw.get("name") or raw.get("title") or "").strip()[:160]
    logic_raw = raw["selective_logic"] if "selective_logic" in raw else raw.get("selectiveLogic")
    enabled = (
        bool(raw["enabled"])
        if "enabled" in raw
        else (not bool(raw["disable"]) if "disable" in raw else True)
    )
    order_raw = raw["insertion_order"] if "insertion_order" in raw else raw.get("order", 100)
    return WorldBookEntry(
        id=uuid.uuid4(), world_book_id=world_book_id, title=title, keys=keys,
        secondary_keys=secondary, selective=bool(raw.get("selective", False)),
        selective_logic=_as_logic(logic_raw), content=content,
        content_digest=compute_content_digest(content), constant=bool(raw.get("constant", False)),
        enabled=enabled, insertion_order=_clamp_int(order_raw, default=100, lo=-100000, hi=100000),
        position=_as_position(raw.get("position")),
        depth=_clamp_int(raw.get("depth"), default=4, lo=0, hi=50),
        token_count=estimate_token_count(content), embedding=None, created_at=now, updated_at=now,
    )


class WorldBookService:
    """单轨世界书 CRUD、词条管理、ST JSON 导入导出与调试召回领域服务。"""

    @staticmethod
    async def list_worldbooks(
        db: AsyncSession, *, current_user_id: uuid.UUID | None,
        scope: WorldBookScope = "mine", character_id: uuid.UUID | None = None,
        keyword: str | None = None, page: int = 1, page_size: int = 20,
    ) -> PaginatedData[WorldBookSummaryData]:
        """分页检索世界书列表, 严格阻断非所有者读取私有世界书。"""
        filters: list[Any] = []
        if scope == "mine":
            if current_user_id is None:
                raise UnauthorizedException("查询个人世界书需要登录")
            filters.append(WorldBook.owner_user_id == current_user_id)
            if character_id is not None:
                filters.append(WorldBook.character_id == character_id)
        elif scope == "public":
            filters.append(WorldBook.is_public.is_(True))
            if character_id is not None:
                filters.append(WorldBook.character_id == character_id)
        else:
            if character_id is None:
                raise BadRequestException("scope=character 时必须提供 character_id")
            filters.append(WorldBook.character_id == character_id)
            vis = (
                or_(WorldBook.is_public.is_(True), WorldBook.owner_user_id == current_user_id)
                if current_user_id is not None
                else WorldBook.is_public.is_(True)
            )
            filters.append(vis)

        if keyword and keyword.strip():
            like = f"%{keyword.strip()}%"
            filters.append(or_(WorldBook.name.ilike(like), WorldBook.description.ilike(like)))

        total = int(
            (await db.execute(select(func.count(WorldBook.id)).where(*filters))).scalar_one() or 0
        )
        stmt = (
            select(WorldBook).where(*filters)
            .order_by(WorldBook.updated_at.desc(), WorldBook.id.desc())
            .offset((page - 1) * page_size).limit(page_size)
        )
        books = list((await db.execute(stmt)).scalars().all())
        counts: dict[uuid.UUID, int] = {}
        if books:
            cnt_stmt = (
                select(WorldBookEntry.world_book_id, func.count(WorldBookEntry.id))
                .where(WorldBookEntry.world_book_id.in_([b.id for b in books]))
                .group_by(WorldBookEntry.world_book_id)
            )
            counts = {wb_id: int(cnt or 0) for wb_id, cnt in (await db.execute(cnt_stmt)).all()}

        items = [
            WorldBookSummaryData(**_book_common_fields(b, entry_count=counts.get(b.id, 0)))
            for b in books
        ]
        return PaginatedData[WorldBookSummaryData](
            items=items, total=total, page=page, page_size=page_size,
            has_more=(page * page_size) < total,
        )

    @staticmethod
    async def create_worldbook(
        db: AsyncSession, *, owner_user_id: uuid.UUID,
        request: WorldBookCreateRequest, commit: bool = True,
    ) -> WorldBookDetailData:
        """创建世界书 (可选校验并绑定本人角色卡)。"""
        if request.character_id is not None:
            await _ensure_character_owned(
                db, character_id=request.character_id, owner_user_id=owner_user_id
            )
        now = datetime.now(UTC)
        book = WorldBook(
            id=uuid.uuid4(), owner_user_id=owner_user_id, character_id=request.character_id,
            name=request.name, description=request.description, is_public=request.is_public,
            scan_depth=request.scan_depth, token_budget=request.token_budget,
            recursive_scan=request.recursive_scan,
            max_recursion_depth=request.max_recursion_depth,
            version=1, created_at=now, updated_at=now,
        )
        book.entries = []
        db.add(book)
        await db.flush()
        if commit:
            await db.commit()
        return _build_detail_data(book)

    @staticmethod
    async def get_worldbook_detail(
        db: AsyncSession, *, worldbook_id: uuid.UUID, current_user_id: uuid.UUID | None
    ) -> WorldBookDetailData:
        """获取世界书详情与全部词条列表 (私有书防 IDOR)。"""
        book = await _load_book(db, worldbook_id, with_entries=True)
        _assert_can_read(book, current_user_id)
        return _build_detail_data(book)

    @staticmethod
    async def update_worldbook(
        db: AsyncSession, *, worldbook_id: uuid.UUID, owner_user_id: uuid.UUID,
        request: WorldBookUpdateRequest, commit: bool = True,
    ) -> WorldBookDetailData:
        """更新世界书配置元数据 (仅所有者)。"""
        book = await _load_book(db, worldbook_id, with_entries=True)
        if book.owner_user_id != owner_user_id:
            raise ForbiddenException("仅世界书所有者可执行此操作")
        if "character_id" in request.model_fields_set:
            if request.character_id is not None:
                await _ensure_character_owned(
                    db, character_id=request.character_id, owner_user_id=owner_user_id
                )
            book.character_id = request.character_id
        for field_name in _BOOK_UPDATABLE_FIELDS:
            if (val := getattr(request, field_name)) is not None:
                setattr(book, field_name, val)
        book.updated_at = datetime.now(UTC)
        await db.flush()
        if commit:
            await db.commit()
        return _build_detail_data(book)

    @staticmethod
    async def delete_worldbook(
        db: AsyncSession, *, worldbook_id: uuid.UUID, owner_user_id: uuid.UUID, commit: bool = True
    ) -> WorldBookDeleteData:
        """删除世界书及其级联词条并驱逐自动机缓存 (仅所有者)。"""
        book = await _load_book(db, worldbook_id, with_entries=False)
        if book.owner_user_id != owner_user_id:
            raise ForbiddenException("仅世界书所有者可执行此操作")
        await db.delete(book)
        await db.flush()
        if commit:
            await db.commit()
        invalidate_worldbook_cache(worldbook_id)
        return WorldBookDeleteData(deleted_id=worldbook_id)

    @staticmethod
    async def create_entry(
        db: AsyncSession, *, worldbook_id: uuid.UUID, owner_user_id: uuid.UUID,
        request: WorldBookEntryCreateRequest, commit: bool = True,
    ) -> WorldBookEntryData:
        """新增词条, 计算正文 SHA-256 摘要与 Token 估算, 并递增世界书版本号。"""
        book = await _load_book(db, worldbook_id, with_entries=False)
        if book.owner_user_id != owner_user_id:
            raise ForbiddenException("仅世界书所有者可执行此操作")
        now = datetime.now(UTC)
        entry = WorldBookEntry(
            id=uuid.uuid4(), world_book_id=book.id, title=request.title,
            keys=list(request.keys), secondary_keys=list(request.secondary_keys),
            selective=request.selective, selective_logic=request.selective_logic,
            content=request.content, content_digest=compute_content_digest(request.content),
            constant=request.constant, enabled=request.enabled,
            insertion_order=request.insertion_order, position=request.position,
            depth=request.depth, token_count=estimate_token_count(request.content),
            embedding=None, created_at=now, updated_at=now,
        )
        book.version += 1
        book.updated_at = now
        db.add(entry)
        await db.flush()
        if commit:
            await db.commit()
        invalidate_worldbook_cache(book.id)
        return _build_entry_data(entry)

    @staticmethod
    async def update_entry(
        db: AsyncSession, *, worldbook_id: uuid.UUID, entry_id: uuid.UUID,
        owner_user_id: uuid.UUID, request: WorldBookEntryUpdateRequest, commit: bool = True,
    ) -> WorldBookEntryData:
        """更新词条; 正文变动时重算摘要与 Token 并清空待重算向量, 同步递增版本号。"""
        book, entry = await _load_owned_book_and_entry(
            db, worldbook_id=worldbook_id, entry_id=entry_id, owner_user_id=owner_user_id
        )
        for field_name in _ENTRY_SIMPLE_FIELDS:
            if (val := getattr(request, field_name)) is not None:
                setattr(entry, field_name, val)
        if request.keys is not None:
            entry.keys = list(request.keys)
        if request.secondary_keys is not None:
            entry.secondary_keys = list(request.secondary_keys)
        if request.content is not None:
            if (new_digest := compute_content_digest(request.content)) != entry.content_digest:
                entry.content_digest = new_digest
                entry.token_count = estimate_token_count(request.content)
                entry.embedding = None
            entry.content = request.content

        now = datetime.now(UTC)
        entry.updated_at = now
        book.version += 1
        book.updated_at = now
        await db.flush()
        if commit:
            await db.commit()
        invalidate_worldbook_cache(book.id)
        return _build_entry_data(entry)

    @staticmethod
    async def delete_entry(
        db: AsyncSession, *, worldbook_id: uuid.UUID, entry_id: uuid.UUID,
        owner_user_id: uuid.UUID, commit: bool = True,
    ) -> WorldBookDeleteData:
        """删除词条并递增世界书版本号使自动机缓存失效。"""
        book, entry = await _load_owned_book_and_entry(
            db, worldbook_id=worldbook_id, entry_id=entry_id, owner_user_id=owner_user_id
        )
        await db.delete(entry)
        book.version += 1
        book.updated_at = datetime.now(UTC)
        await db.flush()
        if commit:
            await db.commit()
        invalidate_worldbook_cache(book.id)
        return WorldBookDeleteData(deleted_id=entry_id, world_book_version=book.version)

    @staticmethod
    async def import_sillytavern_worldbook(
        db: AsyncSession, *, owner_user_id: uuid.UUID,
        request: WorldBookImportRequest, commit: bool = True,
    ) -> WorldBookDetailData:
        """导入标准 SillyTavern WorldBook JSON (兼容字典型与数组型 entries)。"""
        if request.character_id is not None:
            await _ensure_character_owned(
                db, character_id=request.character_id, owner_user_id=owner_user_id
            )
        raw_list = _iter_raw_st_entries(request.entries)
        if len(raw_list) > _MAX_IMPORT_ENTRIES:
            raise BadRequestException(f"单次导入词条数量不能超过 {_MAX_IMPORT_ENTRIES} 条")

        now = datetime.now(UTC)
        recursive_flag = (
            request.recursive_scan
            if request.recursive_scan is not None
            else bool(request.recursive_scanning)
        )
        book = WorldBook(
            id=uuid.uuid4(), owner_user_id=owner_user_id, character_id=request.character_id,
            name=((request.name or "").strip() or "导入的世界书")[:120],
            description=request.description.strip(), is_public=request.is_public,
            scan_depth=request.scan_depth if request.scan_depth is not None else 6,
            token_budget=request.token_budget if request.token_budget is not None else 2048,
            recursive_scan=recursive_flag,
            max_recursion_depth=(
                request.max_recursion_depth if request.max_recursion_depth is not None else 2
            ),
            version=1, created_at=now, updated_at=now,
        )
        parsed = [e for raw in raw_list if (e := _parse_st_entry(book.id, raw, now)) is not None]
        book.entries = parsed
        db.add(book)
        db.add_all(parsed)
        await db.flush()
        if commit:
            await db.commit()
        return _build_detail_data(book)

    @staticmethod
    async def export_sillytavern_worldbook(
        db: AsyncSession, *, worldbook_id: uuid.UUID, current_user_id: uuid.UUID | None
    ) -> WorldBookExportData:
        """导出标准 SillyTavern WorldBook JSON 结构 (私有世界书防 IDOR)。"""
        book = await _load_book(db, worldbook_id, with_entries=True)
        _assert_can_read(book, current_user_id)
        ordered = sorted(book.entries, key=lambda e: (e.insertion_order, e.created_at, str(e.id)))
        exported: dict[str, WorldBookExportEntryData] = {}
        for idx, entry in enumerate(ordered):
            logic, pos = _as_logic(entry.selective_logic), _as_position(entry.position)
            exported[str(idx)] = WorldBookExportEntryData(
                uid=idx, id=idx, comment=entry.title, name=entry.title,
                key=list(entry.keys or []), keys=list(entry.keys or []),
                keysecondary=list(entry.secondary_keys or []),
                secondary_keys=list(entry.secondary_keys or []),
                selective=entry.selective, selective_logic=logic,
                selectiveLogic=_LOGIC_TO_ST_INT[logic], content=entry.content,
                constant=entry.constant, enabled=entry.enabled, disable=not entry.enabled,
                order=entry.insertion_order, insertion_order=entry.insertion_order,
                position=pos, depth=entry.depth,
            )
        return WorldBookExportData(
            name=book.name, description=book.description, scan_depth=book.scan_depth,
            token_budget=book.token_budget, recursive_scanning=book.recursive_scan,
            max_recursion_depth=book.max_recursion_depth,
            extensions={"spikeai_worldbook_id": str(book.id), "version": book.version},
            entries=exported,
        )

    @staticmethod
    async def test_recall_worldbook(
        db: AsyncSession, *, worldbook_id: uuid.UUID, current_user_id: uuid.UUID,
        request: WorldBookTestRecallRequest,
    ) -> WorldBookRecallResult:
        """调试指定世界书的四步混合召回命中结果 (严格执行读权限防越权)。"""
        book = await _load_book(db, worldbook_id, with_entries=False)
        _assert_can_read(book, current_user_id)
        texts = [t for t in request.recent_texts if t.strip()]
        if request.query_text and request.query_text.strip():
            texts.append(request.query_text.strip())
        char_id = request.character_id
        if char_id is None and book.owner_user_id != current_user_id and book.character_id:
            char_id = book.character_id
        return await recall_worldbooks(
            db, user_id=current_user_id, character_id=char_id,
            mounted_worldbook_ids=[book.id], recent_texts=texts,
            query_embedding=request.query_embedding, token_budget=request.token_budget,
        )


__all__ = ["WorldBookService"]
