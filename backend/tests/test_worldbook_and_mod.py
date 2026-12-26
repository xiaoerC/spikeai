"""单轨世界书混合召回与叙事 Mod 付费激活矩阵单元测试套件 (零外部 DB/网络依赖)。

覆盖范围:
- Aho-Corasick 自动机版本化 LRU 缓存命中、``version`` 递增失效与主动驱逐
- ``selective`` 四类次级关键词逻辑 (``and_any`` / ``and_all`` / ``not_any`` / ``not_all``)
- 递归触发扫描深度上限 (``max_recursion_depth <= 3``)、滑动窗口与有向环防死锁
- 四步混合召回优先级去重 (``constant > keyword > semantic``)、Token 预算截断与 ``truncated_count``
- 私有世界书跨用户与无关角色权限隔离防越权 (含召回与 CRUD/导出 IDOR 防线)
- 缺失 ``query_embedding``、非法向量维度或 pgvector 检索异常平滑降级 (``degraded_semantic=True``)
- SillyTavern WorldBook JSON (字典型与数组型 ``entries``) 双向导入导出
- 付费 Mod 未购禁止激活、已购/免费/本人创作允许激活与优先级重排、封禁 Mod 阻断激活与聚合
- 付费购买强校验 ``Idempotency-Key``、升序行锁防死锁、防负余额、90/10 分成与幂等重放
"""

from __future__ import annotations

import math
import operator
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import OperationalError
from sqlalchemy.sql.elements import BooleanClauseList, Grouping, Null

from app.api.v1.mod import router as mod_router
from app.api.v1.world_book import router as world_book_router
from app.core.database import get_async_db
from app.core.errors import (
    BadRequestException,
    ConflictException,
    ErrorCode,
    ForbiddenException,
    InsufficientBalanceException,
    NotFoundException,
)
from app.core.security import get_current_user
from app.main import RequestIDMiddleware, _register_exception_handlers
from app.models.character import Character
from app.models.mod import ModItem, UserActiveMod, UserModPurchase
from app.models.user import User, UserWallet, WalletTransaction
from app.models.world_book import WORLDBOOK_EMBEDDING_DIM, WorldBook, WorldBookEntry
from app.schemas.mod import (
    ActiveModPatchSummary,
    ModActivateRequest,
    ModCreateRequest,
    ModPromptPatch,
    ModRegexRule,
    ModReorderItem,
    ModReorderRequest,
)
from app.schemas.world_book import (
    WorldBookCreateRequest,
    WorldBookEntryCreateRequest,
    WorldBookEntryUpdateRequest,
    WorldBookImportRequest,
    WorldBookTestRecallRequest,
)
from app.services.mod_activation_service import ModActivationService
from app.services.mod_service import (
    ActiveModPatchSummary as ReExportedModPatchSummary,
)
from app.services.mod_service import (
    ModService,
    get_active_mod_patches,
)
from app.services.worldbook.retriever import recall_worldbooks
from app.services.worldbook.scanner import (
    MAX_RECURSION_DEPTH_CAP,
    clear_automaton_cache,
    evaluate_selective_logic,
    get_automaton_cache_stats,
    get_or_compile_automaton,
    invalidate_worldbook_cache,
    scan_worldbook_entries,
)
from app.services.worldbook.worldbook_service import WorldBookService


@pytest.fixture(autouse=True)
def _reset_worldbook_cache() -> None:
    """每个用例前重置 Aho-Corasick 进程内 LRU 缓存, 保障统计断言隔离。"""
    clear_automaton_cache()


class _FakeScalarResult:
    """轻量模拟 SQLAlchemy ``ScalarResult``。"""

    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)


class _FakeExecuteResult:
    """轻量模拟 SQLAlchemy ``Result`` 读取接口。"""

    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)

    def scalar_one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None

    def scalar_one(self) -> Any:
        assert self._rows, "期望至少一条标量结果"
        return self._rows[0]

    def scalars(self) -> _FakeScalarResult:
        return _FakeScalarResult(self._rows)


def _cosine_distance(a: list[float], b: list[float]) -> float:
    """计算两向量的余弦距离 ``1 - cos(a, b)``。"""
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 1.0
    return 1.0 - (dot / (norm_a * norm_b))


def _eval_where_expr(expr: Any, row_by_table: dict[str, Any]) -> bool:
    """递归求值 SQLAlchemy WHERE AST 表达式 (支持 AND / OR / IN / IS / ILIKE)。"""
    if expr is None:
        return True
    if isinstance(expr, Grouping):
        return _eval_where_expr(expr.element, row_by_table)
    if isinstance(expr, BooleanClauseList):
        if expr.operator is operator.or_:
            return any(_eval_where_expr(child, row_by_table) for child in expr.clauses)
        return all(_eval_where_expr(child, row_by_table) for child in expr.clauses)

    left = getattr(expr, "left", None)
    right = getattr(expr, "right", None)
    op = getattr(expr, "operator", None)
    if left is None or op is None:
        return True

    table = getattr(left, "table", None)
    col_name = getattr(left, "name", None)
    if not isinstance(col_name, str):
        return True
    target = (
        row_by_table.get(table.name)
        if table is not None and table.name in row_by_table
        else next(iter(row_by_table.values()))
    )
    actual = getattr(target, col_name, None)
    val = None if isinstance(right, Null) else getattr(right, "value", right)
    op_name = getattr(op, "__name__", str(op))

    if op_name in ("eq", "is_"):
        return bool(actual == val)
    if op_name in ("ne", "is_not"):
        return bool(actual != val)
    if op_name == "in_op":
        return actual in val
    if op_name == "ilike_op":
        needle = str(val).strip("%").lower()
        return needle in str(actual or "").lower()
    if op_name == "le":
        return actual is not None and bool(actual <= val)
    if op_name == "ge":
        return actual is not None and bool(actual >= val)
    return True


def _matches_where(stmt: Any, row_by_table: dict[str, Any]) -> bool:
    """判断内存对象集合是否满足 ``Select`` 的全部 WHERE 条件。"""
    return all(
        _eval_where_expr(criterion, row_by_table)
        for criterion in getattr(stmt, "_where_criteria", ())
    )


class FakeAsyncSession:
    """进程内轻量异步数据库会话模拟器, 支持世界书、语义向量距离与 Mod 账本全流程。"""

    def __init__(self) -> None:
        self.world_books: list[WorldBook] = []
        self.world_book_entries: list[WorldBookEntry] = []
        self.characters: list[Character] = []
        self.mods: list[ModItem] = []
        self.purchases: list[UserModPurchase] = []
        self.active_mods: list[UserActiveMod] = []
        self.wallets: list[UserWallet] = []
        self.transactions: list[WalletTransaction] = []
        self.executed_sql: list[tuple[str, dict[str, Any]]] = []
        self.semantic_error: Exception | None = None
        self.commit_count: int = 0

    def _store_for(self, entity: type[Any]) -> list[Any]:
        mapping: dict[type[Any], list[Any]] = {
            WorldBook: self.world_books,
            WorldBookEntry: self.world_book_entries,
            Character: self.characters,
            ModItem: self.mods,
            UserModPurchase: self.purchases,
            UserActiveMod: self.active_mods,
            UserWallet: self.wallets,
            WalletTransaction: self.transactions,
        }
        return mapping[entity]

    def add(self, instance: Any) -> None:
        store = self._store_for(type(instance))
        if instance not in store:
            store.append(instance)
        if isinstance(instance, WorldBookEntry):
            for book in self.world_books:
                if book.id == instance.world_book_id and instance not in book.entries:
                    book.entries.append(instance)
                    break

    def add_all(self, instances: list[Any]) -> None:
        for item in instances:
            self.add(item)

    async def delete(self, instance: Any) -> None:
        store = self._store_for(type(instance))
        if instance in store:
            store.remove(instance)
        if isinstance(instance, WorldBook):
            self.world_book_entries = [
                e for e in self.world_book_entries if e.world_book_id != instance.id
            ]
        elif isinstance(instance, WorldBookEntry):
            for book in self.world_books:
                if book.id == instance.world_book_id and instance in book.entries:
                    book.entries.remove(instance)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        self.commit_count += 1

    async def rollback(self) -> None:
        return None

    async def execute(self, stmt: Any) -> _FakeExecuteResult:
        compiled = stmt.compile(dialect=postgresql.dialect())
        sql_text = str(compiled)
        params = dict(compiled.params)
        self.executed_sql.append((sql_text, params))

        col_descs = getattr(stmt, "column_descriptions", [])

        # 1. pgvector 余弦相似度语义检索
        if len(col_descs) == 2 and col_descs[1].get("name") == "distance":
            return self._execute_semantic_query(stmt, params)

        # 2. UserActiveMod JOIN ModItem
        if (
            len(col_descs) == 2
            and col_descs[0].get("entity") is UserActiveMod
            and col_descs[1].get("entity") is ModItem
        ):
            return self._execute_active_mod_join(stmt)

        # 3. 词条按世界书分组计数
        if "GROUP BY world_book_entries.world_book_id" in sql_text:
            counts: dict[uuid.UUID, int] = {}
            for entry in self.world_book_entries:
                if _matches_where(stmt, {"world_book_entries": entry}):
                    counts[entry.world_book_id] = counts.get(entry.world_book_id, 0) + 1
            return _FakeExecuteResult(list(counts.items()))

        # 4. COUNT(...) 聚合
        if "count(" in sql_text.lower():
            entity = self._infer_entity(sql_text)
            table_name = entity.__tablename__
            rows = [r for r in self._store_for(entity) if _matches_where(stmt, {table_name: r})]
            return _FakeExecuteResult([len(rows)])

        # 5. 普通单表实体或单列投影
        entity = col_descs[0]["entity"] if col_descs and col_descs[0].get("entity") else None
        if entity is None:
            entity = self._infer_entity(sql_text)
        table_name = entity.__tablename__
        rows = [r for r in self._store_for(entity) if _matches_where(stmt, {table_name: r})]

        if entity is UserWallet and "ORDER BY user_wallets.user_id ASC" in sql_text:
            rows.sort(key=lambda w: w.user_id)
        elif entity is WorldBook:
            rows.sort(key=lambda b: (b.created_at, b.id))
            for book in rows:
                book.entries = [
                    e for e in self.world_book_entries if e.world_book_id == book.id
                ]
        elif entity is ModItem:
            rows.sort(key=lambda m: (m.install_count, m.updated_at, m.id), reverse=True)

        if col_descs and col_descs[0].get("expr") is not None:
            expr = col_descs[0]["expr"]
            col_name = getattr(expr, "name", None)
            if isinstance(col_name, str) and hasattr(entity, col_name):
                rows = [getattr(r, col_name) for r in rows]

        return _FakeExecuteResult(rows)

    def _execute_semantic_query(
        self, stmt: Any, params: dict[str, Any]
    ) -> _FakeExecuteResult:
        if self.semantic_error is not None:
            raise self.semantic_error

        query_vec: list[float] | None = None
        max_dist: float = 1.0
        allowed_book_ids: set[uuid.UUID] | None = None
        for val in params.values():
            if isinstance(val, list) and len(val) == WORLDBOOK_EMBEDDING_DIM:
                query_vec = [float(x) for x in val]
            elif isinstance(val, float):
                max_dist = val
            elif isinstance(val, (list, tuple)) and val and isinstance(val[0], uuid.UUID):
                allowed_book_ids = set(val)

        if query_vec is None:
            return _FakeExecuteResult([])

        matched: list[tuple[WorldBookEntry, float]] = []
        for entry in self.world_book_entries:
            if allowed_book_ids is not None and entry.world_book_id not in allowed_book_ids:
                continue
            if not entry.enabled or entry.embedding is None:
                continue
            dist = _cosine_distance(list(entry.embedding), query_vec)
            if dist <= max_dist:
                matched.append((entry, dist))

        matched.sort(key=lambda pair: pair[1])
        limit_val = getattr(stmt, "_limit_clause", None)
        limit = getattr(limit_val, "value", None)
        if isinstance(limit, int):
            matched = matched[:limit]
        return _FakeExecuteResult(matched)

    def _execute_active_mod_join(self, stmt: Any) -> _FakeExecuteResult:
        mods_by_id = {m.id: m for m in self.mods}
        pairs: list[tuple[UserActiveMod, ModItem]] = []
        for rec in self.active_mods:
            mod = mods_by_id.get(rec.mod_id)
            if mod is None:
                continue
            if _matches_where(stmt, {"user_active_mods": rec, "mod_items": mod}):
                pairs.append((rec, mod))
        pairs.sort(key=lambda pair: (pair[0].priority_order, pair[0].created_at, pair[0].id))
        return _FakeExecuteResult(pairs)

    @staticmethod
    def _infer_entity(sql_text: str) -> type[Any]:
        markers: tuple[tuple[str, type[Any]], ...] = (
            ("FROM world_book_entries", WorldBookEntry),
            ("FROM world_books", WorldBook),
            ("FROM characters", Character),
            ("FROM user_mod_purchases", UserModPurchase),
            ("FROM user_active_mods", UserActiveMod),
            ("FROM mod_items", ModItem),
            ("FROM wallet_transactions", WalletTransaction),
            ("FROM user_wallets", UserWallet),
        )
        for marker, model in markers:
            if marker in sql_text:
                return model
        raise AssertionError(f"未识别的表查询: {sql_text}")


def _make_book(
    *,
    owner_user_id: uuid.UUID,
    name: str = "测试世界书",
    character_id: uuid.UUID | None = None,
    is_public: bool = False,
    scan_depth: int = 6,
    token_budget: int = 2048,
    recursive_scan: bool = False,
    max_recursion_depth: int = 2,
    version: int = 1,
) -> WorldBook:
    now = datetime.now(UTC)
    book = WorldBook(
        id=uuid.uuid4(),
        owner_user_id=owner_user_id,
        character_id=character_id,
        name=name,
        description="",
        is_public=is_public,
        scan_depth=scan_depth,
        token_budget=token_budget,
        recursive_scan=recursive_scan,
        max_recursion_depth=max_recursion_depth,
        version=version,
        created_at=now,
        updated_at=now,
    )
    book.entries = []
    return book


def _make_entry(
    book: WorldBook,
    *,
    title: str,
    content: str,
    keys: list[str] | None = None,
    secondary_keys: list[str] | None = None,
    selective: bool = False,
    selective_logic: str = "and_any",
    constant: bool = False,
    enabled: bool = True,
    insertion_order: int = 100,
    position: str = "before_char",
    depth: int = 4,
    token_count: int = 20,
    embedding: list[float] | None = None,
) -> WorldBookEntry:
    now = datetime.now(UTC)
    entry = WorldBookEntry(
        id=uuid.uuid4(),
        world_book_id=book.id,
        title=title,
        keys=list(keys or []),
        secondary_keys=list(secondary_keys or []),
        selective=selective,
        selective_logic=selective_logic,
        content=content,
        content_digest="stub",
        constant=constant,
        enabled=enabled,
        insertion_order=insertion_order,
        position=position,
        depth=depth,
        token_count=token_count,
        embedding=embedding,
        created_at=now,
        updated_at=now,
    )
    book.entries.append(entry)
    return entry


def _unit_vec(index: int, *, weight_second: tuple[int, float] | None = None) -> list[float]:
    """构造 1536 维确定性单位向量, 便于精确控制余弦距离。"""
    vec = [0.0] * WORLDBOOK_EMBEDDING_DIM
    vec[index] = 1.0
    if weight_second is not None:
        vec[weight_second[0]] = weight_second[1]
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec]


def _make_wallet(
    user_id: uuid.UUID, *, star_coins: int = 0, moon_gems: int = 0
) -> UserWallet:
    now = datetime.now(UTC)
    return UserWallet(
        user_id=user_id,
        star_coins=star_coins,
        moon_gems=moon_gems,
        version=1,
        created_at=now,
        updated_at=now,
    )


def _make_mod(
    *,
    creator_id: uuid.UUID,
    name: str,
    price_amount: int = 0,
    price_currency: str = "star",
    status: str = "published",
    patches: list[dict[str, Any]] | None = None,
    regex_rules: list[dict[str, Any]] | None = None,
    default_vars: dict[str, Any] | None = None,
) -> ModItem:
    now = datetime.now(UTC)
    return ModItem(
        id=uuid.uuid4(),
        creator_id=creator_id,
        name=name,
        summary=f"{name} 简介",
        description=f"{name} 详述",
        category="gameplay",
        icon_url="",
        price_currency=price_currency,
        price_amount=price_amount,
        prompt_patches_json=list(patches or []),
        regex_rules_json=list(regex_rules or []),
        default_variables_json=dict(default_vars or {}),
        version="1.0.0",
        status=status,
        install_count=0,
        created_at=now,
        updated_at=now,
    )


# ---------------------------------------------------------------------------
# 1. Aho-Corasick 自动机编译缓存与 version 递增失效
# ---------------------------------------------------------------------------


def test_automaton_cache_hit_version_invalidation_and_manual_evict() -> None:
    """同版本重复扫描命中缓存, 版本号递增自动重建并淘汰过期版本条目。"""
    owner = uuid.uuid4()
    book = _make_book(owner_user_id=owner, version=1)
    entry_v1 = _make_entry(book, title="星港", keys=["Starport"], content="星港设定")

    first = scan_worldbook_entries(book, ["我们抵达了 starport 码头"])
    assert [m.entry.entry_id for m in first] == [entry_v1.id]
    stats1 = get_automaton_cache_stats()
    assert stats1.misses == 1
    assert stats1.hits == 0
    assert stats1.size == 1

    compiled_v1 = get_or_compile_automaton(book)
    second = scan_worldbook_entries(book, ["再次经过 STARPORT"])
    assert [m.entry.entry_id for m in second] == [entry_v1.id]
    stats2 = get_automaton_cache_stats()
    assert stats2.misses == 1
    assert stats2.hits == 2
    assert stats2.size == 1

    # 变更词条并递增 version 后缓存立即失效并淘汰旧版
    entry_v1.keys = ["Citadel"]
    book.version = 2
    compiled_v2 = get_or_compile_automaton(book)
    assert compiled_v2 is not compiled_v1
    assert compiled_v2.version == 2
    assert get_automaton_cache_stats().size == 1
    assert get_automaton_cache_stats().misses == 2

    assert scan_worldbook_entries(book, ["Starport"]) == []
    hits_v2 = scan_worldbook_entries(book, ["进入 citadel 核心"])
    assert [m.entry.entry_id for m in hits_v2] == [entry_v1.id]

    removed = invalidate_worldbook_cache(book.id)
    assert removed == 1
    assert get_automaton_cache_stats().size == 0


async def test_worldbook_service_entry_mutations_increment_version_and_reset_embedding() -> None:
    """词条增删改必须单调递增世界书版本号、清理旧缓存并在正文变动时清空待重算向量。"""
    db = FakeAsyncSession()
    owner = uuid.uuid4()
    created = await WorldBookService.create_worldbook(
        db,  # type: ignore[arg-type]
        owner_user_id=owner,
        request=WorldBookCreateRequest(name="编年史"),
    )
    assert created.version == 1

    entry_data = await WorldBookService.create_entry(
        db,  # type: ignore[arg-type]
        worldbook_id=created.id,
        owner_user_id=owner,
        request=WorldBookEntryCreateRequest(
            title="龙族",
            keys=["龙族", "Dragon"],
            content="远古龙族栖息于北方雪峰。",
        ),
    )
    book_orm = db.world_books[0]
    assert book_orm.version == 2
    assert entry_data.token_count > 0
    assert len(entry_data.content_digest) == 64

    # 预热缓存并注入模拟向量
    get_or_compile_automaton(book_orm)
    assert get_automaton_cache_stats().size == 1
    entry_orm = db.world_book_entries[0]
    entry_orm.embedding = _unit_vec(0)

    updated = await WorldBookService.update_entry(
        db,  # type: ignore[arg-type]
        worldbook_id=created.id,
        entry_id=entry_data.id,
        owner_user_id=owner,
        request=WorldBookEntryUpdateRequest(content="远古龙族迁徙至赤焰山脉。"),
    )
    assert book_orm.version == 3
    assert updated.has_embedding is False
    assert updated.content_digest != entry_data.content_digest
    assert get_automaton_cache_stats().size == 0

    deleted = await WorldBookService.delete_entry(
        db,  # type: ignore[arg-type]
        worldbook_id=created.id,
        entry_id=entry_data.id,
        owner_user_id=owner,
    )
    assert deleted.world_book_version == 4


# ---------------------------------------------------------------------------
# 2. selective 四类次级关键词逻辑
# ---------------------------------------------------------------------------


def test_selective_logic_all_four_modes() -> None:
    """精确验证 and_any / and_all / not_any / not_all 四种次级逻辑与扫描集成。"""
    assert evaluate_selective_logic(["fire", "ice"], "and_any", "cast fire") is True
    assert evaluate_selective_logic(["fire", "ice"], "and_any", "cast wind") is False

    assert evaluate_selective_logic(["fire", "ice"], "and_all", "cast fire and ice") is True
    assert evaluate_selective_logic(["fire", "ice"], "and_all", "cast fire only") is False

    assert evaluate_selective_logic(["fire", "ice"], "not_any", "cast wind") is True
    assert evaluate_selective_logic(["fire", "ice"], "not_any", "cast ice") is False

    assert evaluate_selective_logic(["fire", "ice"], "not_all", "cast fire only") is True
    assert evaluate_selective_logic(["fire", "ice"], "not_all", "cast wind") is True
    assert evaluate_selective_logic(["fire", "ice"], "not_all", "cast fire and ice") is False

    owner = uuid.uuid4()
    book = _make_book(owner_user_id=owner)
    e_and_any = _make_entry(
        book,
        title="and_any",
        keys=["relic"],
        secondary_keys=["sun", "moon"],
        selective=True,
        selective_logic="and_any",
        content="and_any",
        insertion_order=1,
    )
    e_and_all = _make_entry(
        book,
        title="and_all",
        keys=["relic"],
        secondary_keys=["sun", "moon"],
        selective=True,
        selective_logic="and_all",
        content="and_all",
        insertion_order=2,
    )
    e_not_any = _make_entry(
        book,
        title="not_any",
        keys=["relic"],
        secondary_keys=["sun", "moon"],
        selective=True,
        selective_logic="not_any",
        content="not_any",
        insertion_order=3,
    )
    e_not_all = _make_entry(
        book,
        title="not_all",
        keys=["relic"],
        secondary_keys=["sun", "moon"],
        selective=True,
        selective_logic="not_all",
        content="not_all",
        insertion_order=4,
    )

    # 仅含主词, 无次级词 -> not_any + not_all 命中
    res_none = [m.entry.entry_id for m in scan_worldbook_entries(book, ["Found a RELIC"])]
    assert res_none == [e_not_any.id, e_not_all.id]

    # 含主词 + 部分次级词 (sun) -> and_any + not_all 命中
    res_one = [m.entry.entry_id for m in scan_worldbook_entries(book, ["Relic of the SUN"])]
    assert res_one == [e_and_any.id, e_not_all.id]

    # 含主词 + 全部次级词 (sun + moon) -> and_any + and_all 命中
    res_both = [
        m.entry.entry_id for m in scan_worldbook_entries(book, ["Relic under Sun and Moon"])
    ]
    assert res_both == [e_and_any.id, e_and_all.id]


# ---------------------------------------------------------------------------
# 3. 递归触发扫描深度限制 (<= 3) 与循环防死锁
# ---------------------------------------------------------------------------


def test_recursive_scan_depth_cap_and_window() -> None:
    """递归扫描强制钳制在 max_recursion_depth <= 3, 并遵守 scan_depth 窗口。"""
    owner = uuid.uuid4()
    book = _make_book(
        owner_user_id=owner,
        scan_depth=2,
        recursive_scan=True,
        max_recursion_depth=10,
    )
    e0 = _make_entry(book, title="E0", keys=["k0"], content="triggers k1", insertion_order=0)
    e1 = _make_entry(book, title="E1", keys=["k1"], content="triggers k2", insertion_order=1)
    e2 = _make_entry(book, title="E2", keys=["k2"], content="triggers k3", insertion_order=2)
    e3 = _make_entry(book, title="E3", keys=["k3"], content="triggers k4", insertion_order=3)
    _make_entry(book, title="E4", keys=["k4"], content="too deep", insertion_order=4)

    # 超过 scan_depth=2 之外的早期消息不参与扫描
    assert scan_worldbook_entries(book, ["k0", "noise1", "noise2"]) == []

    matches = scan_worldbook_entries(book, ["noise0", "mention k0"])
    assert [m.entry.entry_id for m in matches] == [e0.id, e1.id, e2.id, e3.id]
    assert [m.recursion_depth for m in matches] == [0, 1, 2, MAX_RECURSION_DEPTH_CAP]
    assert [m.score for m in matches] == [1.0, 0.95, 0.9, 0.85]

    # 关闭递归时仅命中第 0 层
    book.recursive_scan = False
    book.version += 1
    non_rec = scan_worldbook_entries(book, ["mention k0"])
    assert [m.entry.entry_id for m in non_rec] == [e0.id]


def test_recursive_scan_cycle_deadlock_prevention() -> None:
    """存在 A -> B -> C -> A 与自环触发时, visited 集合阻断死循环且不重复产出。"""
    owner = uuid.uuid4()
    book = _make_book(owner_user_id=owner, recursive_scan=True, max_recursion_depth=3)
    a = _make_entry(book, title="A", keys=["alpha"], content="alpha and beta", insertion_order=1)
    b = _make_entry(book, title="B", keys=["beta"], content="gamma and alpha", insertion_order=2)
    c = _make_entry(book, title="C", keys=["gamma"], content="alpha and beta", insertion_order=3)

    matches = scan_worldbook_entries(book, ["start alpha"])
    ids = [m.entry.entry_id for m in matches]
    assert ids == [a.id, b.id, c.id]
    assert len(set(ids)) == 3


# ---------------------------------------------------------------------------
# 4. 混合召回优先级排序 (constant > keyword > semantic) 与 Token 预算截断
# ---------------------------------------------------------------------------


async def test_hybrid_recall_priority_dedup_and_token_budget_truncation() -> None:
    """合并去重严格遵循 constant > keyword > semantic 与 insertion_order 升序并按预算截断。"""
    db = FakeAsyncSession()
    owner = uuid.uuid4()
    book = _make_book(owner_user_id=owner, token_budget=500)
    db.add(book)

    query_vec = _unit_vec(0)
    c1 = _make_entry(
        book,
        title="常驻二",
        keys=["dragon"],
        content="常驻且同时含关键词与向量",
        constant=True,
        insertion_order=20,
        token_count=40,
        embedding=_unit_vec(0),
    )
    c2 = _make_entry(
        book,
        title="常驻一",
        content="更靠前的常驻设定",
        constant=True,
        insertion_order=10,
        token_count=40,
    )
    k1 = _make_entry(
        book,
        title="关键词命中",
        keys=["dragon"],
        content="龙族关键词条目且也命中向量",
        insertion_order=5,
        token_count=50,
        embedding=_unit_vec(0, weight_second=(1, 0.1)),
    )
    s1 = _make_entry(
        book,
        title="语义高分",
        keys=["unrelated1"],
        content="纯语义近邻条目一",
        insertion_order=1,
        token_count=50,
        embedding=_unit_vec(0, weight_second=(2, 0.2)),
    )
    s2 = _make_entry(
        book,
        title="语义次高",
        keys=["unrelated2"],
        content="纯语义近邻条目二",
        insertion_order=2,
        token_count=60,
        embedding=_unit_vec(0, weight_second=(3, 0.4)),
    )
    for e in (c1, c2, k1, s1, s2):
        db.add(e)

    full = await recall_worldbooks(
        db,  # type: ignore[arg-type]
        user_id=owner,
        character_id=None,
        mounted_worldbook_ids=[book.id],
        recent_texts=["我们在雪山见到了 dragon"],
        query_embedding=query_vec,
        token_budget=500,
    )
    assert full.degraded_semantic is False
    assert full.degrade_reason == ""
    assert full.truncated_count == 0
    assert [h.entry_id for h in full.hits] == [c2.id, c1.id, k1.id, s1.id, s2.id]
    assert [h.source for h in full.hits] == [
        "constant",
        "constant",
        "keyword",
        "semantic",
        "semantic",
    ]
    assert full.hit_worldbook_ids == [str(book.id)]
    assert len(full.hit_entry_ids) == 5

    # 预算 140: C2(40) + C1(40) + K1(50) = 130 装入; S1(50) 与 S2(60) 截断
    budgeted = await recall_worldbooks(
        db,  # type: ignore[arg-type]
        user_id=owner,
        character_id=None,
        mounted_worldbook_ids=[book.id],
        recent_texts=["dragon"],
        query_embedding=query_vec,
        token_budget=140,
    )
    assert [h.entry_id for h in budgeted.hits] == [c2.id, c1.id, k1.id]
    assert budgeted.truncated_count == 2


# ---------------------------------------------------------------------------
# 5. 私有世界书跨用户与无关角色权限隔离防越权
# ---------------------------------------------------------------------------


async def test_worldbook_private_cross_user_and_unrelated_character_isolation() -> None:
    """严禁非所有者越权召回/读取私有世界书, 且阻断跨无关角色挂载专属世界书。"""
    db = FakeAsyncSession()
    owner_a, user_b = uuid.uuid4(), uuid.uuid4()
    char_1, char_2 = uuid.uuid4(), uuid.uuid4()

    private_global = _make_book(owner_user_id=owner_a, name="A私有全局", is_public=False)
    private_char1 = _make_book(
        owner_user_id=owner_a, name="A私有角色1", character_id=char_1, is_public=False
    )
    public_char1 = _make_book(
        owner_user_id=owner_a, name="A公开角色1", character_id=char_1, is_public=True
    )
    public_global = _make_book(owner_user_id=owner_a, name="A公开全局", is_public=True)

    for book, secret in (
        (private_global, "secret-global"),
        (private_char1, "secret-char1"),
        (public_char1, "public-char1"),
        (public_global, "public-global"),
    ):
        db.add(book)
        db.add(_make_entry(book, title=secret, content=secret, constant=True))

    # User B 在无角色上下文下挂载 User A 的两本私有书 -> 零命中
    res_cross_user_none = await recall_worldbooks(
        db,  # type: ignore[arg-type]
        user_id=user_b,
        character_id=None,
        mounted_worldbook_ids=[private_global.id, private_char1.id],
        recent_texts=["hello"],
    )
    assert res_cross_user_none.hits == []

    # User B 在 char_1 会话下挂载 A 的私有书 -> 仅可加载 char_1 的公开书, 两本私有书被阻断
    res_cross_user = await recall_worldbooks(
        db,  # type: ignore[arg-type]
        user_id=user_b,
        character_id=char_1,
        mounted_worldbook_ids=[private_global.id, private_char1.id],
        recent_texts=["hello"],
    )
    assert {h.world_book_id for h in res_cross_user.hits} == {public_char1.id}

    # list_worldbooks(scope="character") 对非所有者仅返回公开世界书
    listed_for_b = await WorldBookService.list_worldbooks(
        db,  # type: ignore[arg-type]
        current_user_id=user_b,
        scope="character",
        character_id=char_1,
    )
    assert [item.id for item in listed_for_b.items] == [public_char1.id]

    # User B 在无关角色 char_2 会话中尝试挂载 char_1 的公开专属书 -> 零命中
    res_wrong_char = await recall_worldbooks(
        db,  # type: ignore[arg-type]
        user_id=user_b,
        character_id=char_2,
        mounted_worldbook_ids=[public_char1.id],
        recent_texts=["hello"],
    )
    assert res_wrong_char.hits == []

    # User B 在无角色上下文下挂载 char_1 的公开专属书 -> 零命中
    res_no_char = await recall_worldbooks(
        db,  # type: ignore[arg-type]
        user_id=user_b,
        character_id=None,
        mounted_worldbook_ids=[public_char1.id],
        recent_texts=["hello"],
    )
    assert res_no_char.hits == []

    # User B 在匹配角色 char_1 下可召回 char_1 公开书与全局公开书
    res_allowed = await recall_worldbooks(
        db,  # type: ignore[arg-type]
        user_id=user_b,
        character_id=char_1,
        mounted_worldbook_ids=[public_char1.id, public_global.id, private_char1.id],
        recent_texts=["hello"],
    )
    assert {h.world_book_id for h in res_allowed.hits} == {public_char1.id, public_global.id}

    # 服务层详情、导出、调试召回均拦截跨用户访问私有世界书
    with pytest.raises(ForbiddenException):
        await WorldBookService.get_worldbook_detail(
            db, worldbook_id=private_global.id, current_user_id=user_b  # type: ignore[arg-type]
        )
    with pytest.raises(ForbiddenException):
        await WorldBookService.export_sillytavern_worldbook(
            db, worldbook_id=private_global.id, current_user_id=user_b  # type: ignore[arg-type]
        )
    with pytest.raises(ForbiddenException):
        await WorldBookService.test_recall_worldbook(
            db,  # type: ignore[arg-type]
            worldbook_id=private_global.id,
            current_user_id=user_b,
            request=WorldBookTestRecallRequest(query_text="hello"),
        )


# ---------------------------------------------------------------------------
# 6. 缺失 query_embedding 或 pgvector 异常时平滑降级
# ---------------------------------------------------------------------------


async def test_recall_smooth_degradation_on_missing_invalid_or_failing_semantic() -> None:
    """无向量、向量维度非法或 pgvector 查询异常时必须平滑降级且不抛异常。"""
    db = FakeAsyncSession()
    owner = uuid.uuid4()
    book = _make_book(owner_user_id=owner)
    db.add(book)
    kw_entry = _make_entry(
        book,
        title="关键词词条",
        keys=["eclipse"],
        content="日蚀降临",
        embedding=_unit_vec(0),
    )
    db.add(kw_entry)

    # 1. query_embedding 为空
    r_missing = await recall_worldbooks(
        db,  # type: ignore[arg-type]
        user_id=owner,
        character_id=None,
        mounted_worldbook_ids=[book.id],
        recent_texts=["Watch the eclipse"],
        query_embedding=None,
    )
    assert r_missing.degraded_semantic is True
    assert r_missing.degrade_reason == "query_embedding_missing"
    assert [h.entry_id for h in r_missing.hits] == [kw_entry.id]

    # 2. 向量维度非法
    r_bad_dim = await recall_worldbooks(
        db,  # type: ignore[arg-type]
        user_id=owner,
        character_id=None,
        mounted_worldbook_ids=[book.id],
        recent_texts=["Watch the eclipse"],
        query_embedding=[0.1, 0.2, 0.3],
    )
    assert r_bad_dim.degraded_semantic is True
    assert r_bad_dim.degrade_reason == "invalid_embedding_dim:3"
    assert [h.entry_id for h in r_bad_dim.hits] == [kw_entry.id]

    # 3. pgvector 底层查询抛出 OperationalError
    db.semantic_error = OperationalError("SELECT", {}, Exception("pgvector offline"))
    r_db_err = await recall_worldbooks(
        db,  # type: ignore[arg-type]
        user_id=owner,
        character_id=None,
        mounted_worldbook_ids=[book.id],
        recent_texts=["Watch the eclipse"],
        query_embedding=_unit_vec(0),
    )
    assert r_db_err.degraded_semantic is True
    assert r_db_err.degrade_reason == "semantic_query_error:OperationalError"
    assert [h.entry_id for h in r_db_err.hits] == [kw_entry.id]


# ---------------------------------------------------------------------------
# 7. SillyTavern WorldBook JSON (字典型与数组型 entries) 双向导入导出
# ---------------------------------------------------------------------------


async def test_sillytavern_worldbook_dict_and_list_roundtrip() -> None:
    """兼容导入字典型与数组型 ST entries, 导出后可无损回导。"""
    db = FakeAsyncSession()
    owner = uuid.uuid4()

    dict_payload = WorldBookImportRequest(
        name="阿瓦隆设定集",
        description="字典型 ST 导出样本",
        recursive_scanning=True,
        max_recursion_depth=3,
        entries={
            "1": {
                "comment": "圣剑",
                "key": ["Excalibur", "圣剑"],
                "keysecondary": ["湖中仙女", "誓言"],
                "selective": True,
                "selectiveLogic": 3,
                "content": "湖中铸就的誓约之剑。",
                "constant": False,
                "disable": False,
                "order": 20,
                "position": 4,
                "depth": 2,
            },
            "0": {
                "comment": "总纲",
                "key": [],
                "content": "阿瓦隆位于迷雾尽头。",
                "constant": True,
                "disable": False,
                "order": 5,
                "position": "before_char",
            },
            "2": {
                "comment": "已停用草稿",
                "key": ["draft"],
                "content": "禁用词条",
                "disable": True,
                "order": 30,
            },
        },
    )
    imported = await WorldBookService.import_sillytavern_worldbook(
        db, owner_user_id=owner, request=dict_payload  # type: ignore[arg-type]
    )
    assert imported.name == "阿瓦隆设定集"
    assert imported.recursive_scan is True
    assert imported.max_recursion_depth == 3
    assert imported.entry_count == 3
    assert [e.title for e in imported.entries] == ["总纲", "圣剑", "已停用草稿"]
    sword = imported.entries[1]
    assert sword.selective is True
    assert sword.selective_logic == "and_all"
    assert sword.position == "at_depth"
    assert sword.depth == 2
    assert imported.entries[2].enabled is False

    exported = await WorldBookService.export_sillytavern_worldbook(
        db, worldbook_id=imported.id, current_user_id=owner  # type: ignore[arg-type]
    )
    assert exported.recursive_scanning is True
    assert list(exported.entries.keys()) == ["0", "1", "2"]
    assert exported.entries["1"].selectiveLogic == 3
    assert exported.entries["1"].selective_logic == "and_all"
    assert exported.entries["2"].disable is True
    assert exported.entries["2"].enabled is False
    assert exported.extensions["spikeai_worldbook_id"] == str(imported.id)

    # 使用数组型 entries 回导验证双向兼容
    list_payload = WorldBookImportRequest(
        name="数组型回导",
        entries=[item.model_dump() for item in exported.entries.values()],
    )
    reimported = await WorldBookService.import_sillytavern_worldbook(
        db, owner_user_id=owner, request=list_payload  # type: ignore[arg-type]
    )
    assert reimported.entry_count == 3
    assert [e.content for e in reimported.entries] == [e.content for e in imported.entries]
    assert reimported.entries[1].selective_logic == "and_all"
    assert reimported.entries[1].position == "at_depth"
    assert reimported.entries[2].enabled is False


# ---------------------------------------------------------------------------
# 8. 付费/免费/本人/封禁 Mod 激活权限与优先级重排
# ---------------------------------------------------------------------------


async def test_mod_activation_permissions_and_priority_reorder() -> None:
    """验证付费 Mod 未购阻断、已购/免费/本人允许激活与优先级重排。"""
    assert ReExportedModPatchSummary is ActiveModPatchSummary

    db = FakeAsyncSession()
    creator_id, buyer_id = uuid.uuid4(), uuid.uuid4()
    db.add(_make_wallet(creator_id, star_coins=10))
    db.add(_make_wallet(buyer_id, star_coins=500))

    paid_mod = _make_mod(
        creator_id=creator_id,
        name="高阶文风模组",
        price_amount=100,
        patches=[{"anchor": "after_char", "content": "PAID_PATCH", "enabled": True}],
        regex_rules=[{"name": "clean", "pattern": r"foo", "replacement": "bar", "scope": "output"}],
        default_vars={"tone": "noir", "shared": "from_paid"},
    )
    free_mod = _make_mod(
        creator_id=creator_id,
        name="免费工具模组",
        price_amount=0,
        patches=[{"anchor": "after_char", "content": "FREE_PATCH", "enabled": True}],
        default_vars={"shared": "from_free"},
    )
    db.add_all([paid_mod, free_mod])

    # 未购买付费 Mod: 详情脱敏且禁止激活
    detail_before = await ModService.get_mod_detail(
        db, mod_id=paid_mod.id, current_user_id=buyer_id  # type: ignore[arg-type]
    )
    assert detail_before.is_purchased is False
    assert detail_before.prompt_patch_count == 1
    assert detail_before.prompt_patches == []
    assert detail_before.regex_rules == []
    assert detail_before.default_variables == {}

    with pytest.raises(ForbiddenException):
        await ModActivationService.activate_mod(
            db,  # type: ignore[arg-type]
            user_id=buyer_id,
            mod_id=paid_mod.id,
            request=ModActivateRequest(is_active=True),
        )

    # 本人创作付费 Mod 无需购买即可直接激活
    creator_act = await ModActivationService.activate_mod(
        db,  # type: ignore[arg-type]
        user_id=creator_id,
        mod_id=paid_mod.id,
        request=ModActivateRequest(is_active=True, priority_order=5),
    )
    assert creator_act.is_active is True
    assert paid_mod.install_count == 1

    # 免费 Mod 直接允许普通用户激活
    free_act = await ModActivationService.activate_mod(
        db,  # type: ignore[arg-type]
        user_id=buyer_id,
        mod_id=free_mod.id,
        request=ModActivateRequest(is_active=True, priority_order=10),
    )
    assert free_act.is_active is True
    assert free_mod.install_count == 1

    # 购买付费 Mod 后允许查看完整源码并激活
    await ModActivationService.purchase_mod(
        db,  # type: ignore[arg-type]
        buyer_id=buyer_id,
        mod_id=paid_mod.id,
        idempotency_key="mod-buy-001",
    )
    detail_after = await ModService.get_mod_detail(
        db, mod_id=paid_mod.id, current_user_id=buyer_id  # type: ignore[arg-type]
    )
    assert detail_after.is_purchased is True
    assert len(detail_after.prompt_patches) == 1

    paid_act = await ModActivationService.activate_mod(
        db,  # type: ignore[arg-type]
        user_id=buyer_id,
        mod_id=paid_mod.id,
        request=ModActivateRequest(is_active=True, priority_order=20),
    )
    assert paid_act.is_active is True
    assert paid_mod.install_count == 2

    # 初始优先级: free(10) 在 paid(20) 之前; 重排后 paid(1) 在 free(50) 之前
    summary_before = await get_active_mod_patches(db, buyer_id)  # type: ignore[arg-type]
    assert summary_before.active_mod_ids == [str(free_mod.id), str(paid_mod.id)]
    assert summary_before.patches_by_anchor["after_char"] == ["FREE_PATCH", "PAID_PATCH"]
    assert summary_before.default_variables["shared"] == "from_paid"

    matrix = await ModActivationService.reorder_active_mods(
        db,  # type: ignore[arg-type]
        user_id=buyer_id,
        request=ModReorderRequest(
            items=[
                ModReorderItem(mod_id=paid_mod.id, priority_order=1, is_active=True),
                ModReorderItem(mod_id=free_mod.id, priority_order=50, is_active=True),
            ]
        ),
    )
    assert matrix.patch_summary.active_mod_ids == [str(paid_mod.id), str(free_mod.id)]
    assert matrix.patch_summary.patches_by_anchor["after_char"] == ["PAID_PATCH", "FREE_PATCH"]
    assert matrix.patch_summary.default_variables["shared"] == "from_free"

    with pytest.raises(BadRequestException):
        await ModActivationService.reorder_active_mods(
            db,  # type: ignore[arg-type]
            user_id=buyer_id,
            request=ModReorderRequest(
                items=[
                    ModReorderItem(mod_id=paid_mod.id, priority_order=1),
                    ModReorderItem(mod_id=paid_mod.id, priority_order=2),
                ]
            ),
        )
    with pytest.raises(NotFoundException):
        await ModActivationService.reorder_active_mods(
            db,  # type: ignore[arg-type]
            user_id=buyer_id,
            request=ModReorderRequest(
                items=[ModReorderItem(mod_id=uuid.uuid4(), priority_order=1)]
            ),
        )


async def test_banned_mod_blocks_activation_reorder_and_patch_summary() -> None:
    """被封禁 Mod 严禁激活或经重排重新启用, 且立即从补丁聚合摘要中剔除。"""
    db = FakeAsyncSession()
    creator_id, user_id = uuid.uuid4(), uuid.uuid4()
    banned_mod = _make_mod(
        creator_id=creator_id,
        name="违规模组",
        price_amount=0,
        status="banned",
        patches=[{"anchor": "system_head", "content": "BANNED_PATCH", "enabled": True}],
    )
    later_banned = _make_mod(
        creator_id=creator_id,
        name="后续封禁模组",
        price_amount=0,
        status="published",
        patches=[{"anchor": "after_char", "content": "LATER_BANNED", "enabled": True}],
    )
    db.add_all([banned_mod, later_banned])

    with pytest.raises(ForbiddenException):
        await ModActivationService.activate_mod(
            db,  # type: ignore[arg-type]
            user_id=creator_id,
            mod_id=banned_mod.id,
            request=ModActivateRequest(is_active=True),
        )

    await ModActivationService.activate_mod(
        db,  # type: ignore[arg-type]
        user_id=user_id,
        mod_id=later_banned.id,
        request=ModActivateRequest(is_active=True, priority_order=10),
    )
    later_banned.status = "banned"

    summary = await get_active_mod_patches(db, user_id)  # type: ignore[arg-type]
    assert summary.active_mod_ids == []
    assert summary.patches_by_anchor == {}

    with pytest.raises(ForbiddenException):
        await ModActivationService.reorder_active_mods(
            db,  # type: ignore[arg-type]
            user_id=user_id,
            request=ModReorderRequest(
                items=[ModReorderItem(mod_id=later_banned.id, priority_order=1, is_active=True)]
            ),
        )

    # 允许用户主动停用先前已装配的被封禁 Mod
    deactivated = await ModActivationService.activate_mod(
        db,  # type: ignore[arg-type]
        user_id=user_id,
        mod_id=later_banned.id,
        request=ModActivateRequest(is_active=False),
    )
    assert deactivated.is_active is False


# ---------------------------------------------------------------------------
# 9. 付费购买强幂等、防负余额、升序双锁与 HTTP Idempotency-Key 拦截
# ---------------------------------------------------------------------------


async def test_mod_purchase_idempotency_negative_balance_and_asc_lock() -> None:
    """校验付费购买强制升序锁双钱包、余额不足阻断防负余额、90/10 记账与幂等重放。"""
    db = FakeAsyncSession()
    # 故意让 buyer_id > creator_id 验证升序排序不受传参顺序影响
    low_id = uuid.UUID("00000000-0000-0000-0000-000000000001")
    high_id = uuid.UUID("00000000-0000-0000-0000-000000000002")
    other_user = uuid.UUID("00000000-0000-0000-0000-000000000003")

    creator_wallet = _make_wallet(low_id, star_coins=20)
    buyer_wallet = _make_wallet(high_id, star_coins=50)
    other_wallet = _make_wallet(other_user, star_coins=500)
    db.add_all([creator_wallet, buyer_wallet, other_wallet])

    paid_mod = _make_mod(creator_id=low_id, name="史诗剧本模组", price_amount=100)
    other_mod = _make_mod(creator_id=low_id, name="另一付费模组", price_amount=100)
    db.add_all([paid_mod, other_mod])

    # 非法幂等键拒绝
    with pytest.raises(BadRequestException):
        await ModActivationService.purchase_mod(
            db,  # type: ignore[arg-type]
            buyer_id=high_id,
            mod_id=paid_mod.id,
            idempotency_key="x",
        )

    # 余额不足 (50 < 100): 抛 InsufficientBalanceException, 严禁余额变负或落账
    with pytest.raises(InsufficientBalanceException):
        await ModActivationService.purchase_mod(
            db,  # type: ignore[arg-type]
            buyer_id=high_id,
            mod_id=paid_mod.id,
            idempotency_key="idem-poor-001",
        )
    assert buyer_wallet.star_coins == 50
    assert creator_wallet.star_coins == 20
    assert db.transactions == []
    assert db.purchases == []

    # 充值后首次购买成功: 90/10 分成 + 升序 FOR UPDATE
    buyer_wallet.star_coins = 250
    res = await ModActivationService.purchase_mod(
        db,  # type: ignore[arg-type]
        buyer_id=high_id,
        mod_id=paid_mod.id,
        idempotency_key="idem-buy-001",
    )
    assert res.already_owned is False
    assert res.amount_paid == 100
    assert res.creator_net_amount == 90
    assert res.platform_fee == 10
    assert res.buyer_balance_after == 150
    assert buyer_wallet.star_coins == 150
    assert creator_wallet.star_coins == 110
    assert len(db.transactions) == 2
    assert len(db.purchases) == 1

    lock_sqls = [
        sql
        for sql, _ in db.executed_sql
        if "FROM user_wallets" in sql and "FOR UPDATE" in sql
    ]
    assert lock_sqls
    assert any("ORDER BY user_wallets.user_id ASC" in sql for sql in lock_sqls)

    # 同用户 + 同 Mod + 同 Idempotency-Key 幂等重放不重复扣款
    replay = await ModActivationService.purchase_mod(
        db,  # type: ignore[arg-type]
        buyer_id=high_id,
        mod_id=paid_mod.id,
        idempotency_key="idem-buy-001",
    )
    assert replay.already_owned is True
    assert replay.transaction_id == res.transaction_id
    assert replay.creator_transaction_id == res.creator_transaction_id
    assert replay.buyer_balance_after == 150
    assert buyer_wallet.star_coins == 150
    assert len(db.transactions) == 2

    # 跨用户复用同一 Idempotency-Key -> ConflictException
    with pytest.raises(ConflictException):
        await ModActivationService.purchase_mod(
            db,  # type: ignore[arg-type]
            buyer_id=other_user,
            mod_id=paid_mod.id,
            idempotency_key="idem-buy-001",
        )

    # 同用户将已用 Idempotency-Key 用于购买其他 Mod -> ConflictException
    with pytest.raises(ConflictException):
        await ModActivationService.purchase_mod(
            db,  # type: ignore[arg-type]
            buyer_id=high_id,
            mod_id=other_mod.id,
            idempotency_key="idem-buy-001",
        )

    # 已拥有该 Mod 时换新幂等键再次购买 -> 不重复扣款直接返回 already_owned=True
    re_buy = await ModActivationService.purchase_mod(
        db,  # type: ignore[arg-type]
        buyer_id=high_id,
        mod_id=paid_mod.id,
        idempotency_key="idem-buy-002",
    )
    assert re_buy.already_owned is True
    assert buyer_wallet.star_coins == 150
    assert len(db.transactions) == 2

    # 封禁与未公开 Mod 禁止购买; 免费与本人创作 Mod 零扣款返回 already_owned=True
    banned_mod = _make_mod(creator_id=low_id, name="封禁付费", price_amount=50, status="banned")
    draft_mod = _make_mod(creator_id=low_id, name="草稿付费", price_amount=50, status="draft")
    free_mod = _make_mod(creator_id=low_id, name="免费模组", price_amount=0, status="published")
    db.add_all([banned_mod, draft_mod, free_mod])

    with pytest.raises(ForbiddenException):
        await ModActivationService.purchase_mod(
            db, buyer_id=high_id, mod_id=banned_mod.id, idempotency_key="idem-ban-01"  # type: ignore[arg-type]
        )
    with pytest.raises(ForbiddenException):
        await ModActivationService.purchase_mod(
            db, buyer_id=high_id, mod_id=draft_mod.id, idempotency_key="idem-draft-01"  # type: ignore[arg-type]
        )
    free_res = await ModActivationService.purchase_mod(
        db, buyer_id=high_id, mod_id=free_mod.id, idempotency_key="idem-free-01"  # type: ignore[arg-type]
    )
    assert free_res.amount_paid == 0
    assert free_res.already_owned is True
    self_res = await ModActivationService.purchase_mod(
        db, buyer_id=low_id, mod_id=paid_mod.id, idempotency_key="idem-self-01"  # type: ignore[arg-type]
    )
    assert self_res.amount_paid == 0
    assert self_res.already_owned is True


async def test_mod_purchase_http_route_requires_idempotency_key() -> None:
    """REST 路由 POST /api/v1/mods/{mod_id}/purchase 缺失 Idempotency-Key 时返回 400 规范响应。"""
    db = FakeAsyncSession()
    creator_id, buyer_id = uuid.uuid4(), uuid.uuid4()
    db.add_all([_make_wallet(creator_id, star_coins=0), _make_wallet(buyer_id, star_coins=300)])
    paid_mod = _make_mod(creator_id=creator_id, name="HTTP 付费模组", price_amount=100)
    db.add(paid_mod)

    fake_user = User(
        id=buyer_id,
        email="buyer@example.com",
        hashed_password="stub",
        invite_code="INV12345",
        status="active",
        token_version=1,
    )

    test_app = FastAPI()
    test_app.add_middleware(RequestIDMiddleware)
    _register_exception_handlers(test_app)
    test_app.include_router(mod_router, prefix="/api/v1")
    test_app.include_router(world_book_router, prefix="/api/v1")

    async def _override_db() -> Any:
        yield db

    test_app.dependency_overrides[get_async_db] = _override_db
    test_app.dependency_overrides[get_current_user] = lambda: fake_user

    transport = ASGITransport(app=test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        missing_resp = await client.post(f"/api/v1/mods/{paid_mod.id}/purchase")
        assert missing_resp.status_code == 400
        assert missing_resp.json()["code"] == ErrorCode.BAD_REQUEST

        ok_resp = await client.post(
            f"/api/v1/mods/{paid_mod.id}/purchase",
            headers={"Idempotency-Key": "http-mod-buy-001"},
        )
        assert ok_resp.status_code == 200
        body = ok_resp.json()
        assert body["code"] == ErrorCode.OK
        assert body["data"]["amount_paid"] == 100
        assert body["data"]["buyer_balance_after"] == 200

        # 验证 ModCreateRequest 安全正则校验拦截非法语法与非法标志位
        created = await ModService.create_mod(
            db,  # type: ignore[arg-type]
            creator_id=buyer_id,
            request=ModCreateRequest(
                name="合法正则模组",
                prompt_patches=[ModPromptPatch(anchor="system_head", content="RULE")],
                regex_rules=[ModRegexRule(name="r1", pattern=r"\d+", replacement="#", flags="im")],
            ),
        )
        assert created.regex_rules[0].flags == "im"
        with pytest.raises(ValidationError):
            ModRegexRule(name="bad_flag", pattern=r"\d+", flags="g")
        with pytest.raises(ValidationError):
            ModRegexRule(name="bad_syntax", pattern=r"[unclosed")
