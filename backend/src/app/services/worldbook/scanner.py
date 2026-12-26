"""基于 pyahocorasick 的世界书确定性关键词扫描器与版本化 LRU 缓存。

按 ``(world_book_id, version)`` 缓存已编译自动机, 词条变更递增 ``version`` 后自动失效重建;
支持大小写不敏感主关键词触发、``selective`` 四类次级逻辑与受控递归扫描 (深度 <= 3, 防环)。

Usage:
    from app.services.worldbook.scanner import (
        compute_content_digest,
        estimate_token_count,
        scan_worldbook_entries,
    )
"""

from __future__ import annotations

import hashlib
import importlib
import uuid
from collections import OrderedDict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Final, Protocol, cast

from app.models.world_book import WorldBook, WorldBookEntry


class _AutomatonProtocol(Protocol):
    """``pyahocorasick.Automaton`` 最小类型协议。"""

    def add_word(self, key: str, value: object) -> bool: ...
    def make_automaton(self) -> None: ...
    def iter(self, text: str) -> Iterator[tuple[int, object]]: ...


class _AhoCorasickModule(Protocol):
    """``pyahocorasick`` 模块最小工厂协议。"""

    def Automaton(self) -> _AutomatonProtocol: ...


_ahocorasick: _AhoCorasickModule = cast(
    _AhoCorasickModule, importlib.import_module("ahocorasick")
)

MAX_RECURSION_DEPTH_CAP: Final[int] = 3
AUTOMATON_CACHE_MAXSIZE: Final[int] = 512


@dataclass(frozen=True)
class ScannableEntry:
    """脱离 ORM 会话状态的不可变词条扫描快照, 便于自动机安全缓存。"""

    entry_id: uuid.UUID
    world_book_id: uuid.UUID
    title: str
    content: str
    position: str
    depth: int
    insertion_order: int
    token_count: int
    constant: bool
    selective: bool
    selective_logic: str
    primary_keys: tuple[str, ...]
    secondary_keys: tuple[str, ...]


@dataclass(frozen=True)
class CompiledBookAutomaton:
    """单本世界书特定版本号下已编译的 Aho-Corasick 自动机与词条索引。"""

    world_book_id: uuid.UUID
    version: int
    automaton: _AutomatonProtocol | None
    entries_by_id: dict[uuid.UUID, ScannableEntry]


@dataclass(frozen=True)
class KeywordMatch:
    """单次关键词扫描命中的词条结果与递归深度元信息。"""

    entry: ScannableEntry
    recursion_depth: int
    score: float


@dataclass(frozen=True)
class AutomatonCacheStats:
    """自动机 LRU 缓存命中统计快照。"""

    hits: int
    misses: int
    size: int
    maxsize: int


_automaton_cache: OrderedDict[tuple[uuid.UUID, int], CompiledBookAutomaton] = OrderedDict()
_cache_hits: int = 0
_cache_misses: int = 0


def compute_content_digest(content: str) -> str:
    """计算词条正文的 SHA-256 十六进制摘要, 用于变更检测与按需重向量化。"""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def estimate_token_count(text: str) -> int:
    """按中英混合保守启发式估算正文 Token 占用量 (零外部模型依赖)。"""
    stripped = text.strip()
    if not stripped:
        return 0
    non_ascii = sum(1 for ch in stripped if ord(ch) > 127)
    ascii_chars = len(stripped) - non_ascii
    return max(1, non_ascii + (ascii_chars + 3) // 4)


def clear_automaton_cache() -> None:
    """清空全部自动机 LRU 缓存并重置统计计数 (用于单元测试隔离)。"""
    global _cache_hits, _cache_misses
    _automaton_cache.clear()
    _cache_hits = 0
    _cache_misses = 0


def invalidate_worldbook_cache(world_book_id: uuid.UUID) -> int:
    """主动驱逐指定世界书全部版本号对应的缓存自动机, 返回移除条数。"""
    stale_keys = [key for key in _automaton_cache if key[0] == world_book_id]
    for key in stale_keys:
        _automaton_cache.pop(key, None)
    return len(stale_keys)


def get_automaton_cache_stats() -> AutomatonCacheStats:
    """返回当前自动机 LRU 缓存的命中次数、未命中次数与容量快照。"""
    return AutomatonCacheStats(
        hits=_cache_hits,
        misses=_cache_misses,
        size=len(_automaton_cache),
        maxsize=AUTOMATON_CACHE_MAXSIZE,
    )


def _normalize_folded_keys(raw_keys: Sequence[str] | None) -> tuple[str, ...]:
    """将关键词列表归一化为去空、大小写折叠且保序去重的元组。"""
    if not raw_keys:
        return ()
    seen: set[str] = set()
    normalized: list[str] = []
    for item in raw_keys:
        cleaned = str(item).strip().casefold()
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        normalized.append(cleaned)
    return tuple(normalized)


def _to_scannable_entry(entry: WorldBookEntry) -> ScannableEntry:
    """将 ORM 词条转换为不可变扫描快照。"""
    token_count = (
        entry.token_count if entry.token_count > 0 else estimate_token_count(entry.content)
    )
    return ScannableEntry(
        entry_id=entry.id,
        world_book_id=entry.world_book_id,
        title=entry.title,
        content=entry.content,
        position=entry.position,
        depth=entry.depth,
        insertion_order=entry.insertion_order,
        token_count=token_count,
        constant=entry.constant,
        selective=entry.selective,
        selective_logic=entry.selective_logic,
        primary_keys=_normalize_folded_keys(entry.keys),
        secondary_keys=_normalize_folded_keys(entry.secondary_keys),
    )


def _compile_book_automaton(
    world_book_id: uuid.UUID,
    version: int,
    entries: Sequence[WorldBookEntry],
) -> CompiledBookAutomaton:
    """将世界书下所有启用且含主关键词的词条编译为 Aho-Corasick 自动机。"""
    entries_by_id: dict[uuid.UUID, ScannableEntry] = {}
    key_to_entry_ids: dict[str, list[uuid.UUID]] = {}

    for raw_entry in entries:
        if not raw_entry.enabled:
            continue
        snap = _to_scannable_entry(raw_entry)
        entries_by_id[snap.entry_id] = snap
        for key in snap.primary_keys:
            bucket = key_to_entry_ids.setdefault(key, [])
            if snap.entry_id not in bucket:
                bucket.append(snap.entry_id)

    automaton: _AutomatonProtocol | None = None
    if key_to_entry_ids:
        built = _ahocorasick.Automaton()
        for key, entry_ids in key_to_entry_ids.items():
            built.add_word(key, tuple(entry_ids))
        built.make_automaton()
        automaton = built

    return CompiledBookAutomaton(
        world_book_id=world_book_id,
        version=version,
        automaton=automaton,
        entries_by_id=entries_by_id,
    )


def get_or_compile_automaton(
    world_book: WorldBook,
    entries: Sequence[WorldBookEntry] | None = None,
) -> CompiledBookAutomaton:
    """按 ``(world_book.id, world_book.version)`` 获取或编译 LRU 缓存自动机。"""
    global _cache_hits, _cache_misses
    cache_key = (world_book.id, world_book.version)
    cached = _automaton_cache.get(cache_key)
    if cached is not None:
        _automaton_cache.move_to_end(cache_key)
        _cache_hits += 1
        return cached

    _cache_misses += 1
    source_entries = world_book.entries if entries is None else entries
    compiled = _compile_book_automaton(world_book.id, world_book.version, source_entries)

    # 移除同一世界书的早期版本号条目, 避免过期版本号长期占用缓存配额
    stale_keys = [
        k for k in _automaton_cache if k[0] == world_book.id and k[1] != world_book.version
    ]
    for stale in stale_keys:
        _automaton_cache.pop(stale, None)

    _automaton_cache[cache_key] = compiled
    while len(_automaton_cache) > AUTOMATON_CACHE_MAXSIZE:
        _automaton_cache.popitem(last=False)
    return compiled


def evaluate_selective_logic(
    secondary_keys: Sequence[str],
    selective_logic: str,
    haystack_folded: str,
) -> bool:
    """评估 ``selective=True`` 时的四类次级关键词逻辑 (输入均已大小写折叠)。"""
    if not secondary_keys:
        return True
    if selective_logic == "and_any":
        return any(sk in haystack_folded for sk in secondary_keys)
    if selective_logic == "and_all":
        return all(sk in haystack_folded for sk in secondary_keys)
    if selective_logic == "not_any":
        return not any(sk in haystack_folded for sk in secondary_keys)
    if selective_logic == "not_all":
        return not all(sk in haystack_folded for sk in secondary_keys)
    return any(sk in haystack_folded for sk in secondary_keys)


def _match_text_once(
    compiled: CompiledBookAutomaton,
    scan_text_folded: str,
    selective_context_folded: str,
    visited_entry_ids: set[uuid.UUID],
) -> list[ScannableEntry]:
    """在单轮扫描文本中执行 Aho-Corasick 匹配与次级关键词过滤, 跳过已访问词条。"""
    if compiled.automaton is None or not scan_text_folded:
        return []

    candidate_ids: list[uuid.UUID] = []
    seen_round: set[uuid.UUID] = set()
    for _end_idx, payload in compiled.automaton.iter(scan_text_folded):
        if not isinstance(payload, tuple):
            continue
        for entry_id in payload:
            if not isinstance(entry_id, uuid.UUID):
                continue
            if entry_id in visited_entry_ids or entry_id in seen_round:
                continue
            seen_round.add(entry_id)
            candidate_ids.append(entry_id)

    matched: list[ScannableEntry] = []
    for entry_id in candidate_ids:
        snap = compiled.entries_by_id.get(entry_id)
        if snap is None:
            continue
        if snap.selective and not evaluate_selective_logic(
            snap.secondary_keys,
            snap.selective_logic,
            selective_context_folded,
        ):
            continue
        matched.append(snap)
    matched.sort(key=lambda item: (item.insertion_order, str(item.entry_id)))
    return matched


def scan_worldbook_entries(
    world_book: WorldBook,
    recent_texts: Sequence[str],
    *,
    entries: Sequence[WorldBookEntry] | None = None,
    initial_visited_ids: set[uuid.UUID] | None = None,
) -> list[KeywordMatch]:
    """执行单本世界书的 Aho-Corasick 关键词扫描与受控递归扩展。

    按 ``world_book.scan_depth`` 截取最近对话文本并大小写折叠扫描;
    若开启 ``recursive_scan``, 严格受限于 ``min(max_recursion_depth, 3)`` 且以
    ``visited_entry_ids`` 阻断任意长度的循环触发。
    """
    compiled = get_or_compile_automaton(world_book, entries=entries)
    if compiled.automaton is None or not recent_texts:
        return []

    window_size = max(1, world_book.scan_depth)
    window_texts = [text for text in recent_texts[-window_size:] if text]
    if not window_texts:
        return []

    base_folded = "\n".join(window_texts).casefold()
    visited: set[uuid.UUID] = set(initial_visited_ids or ())
    results: list[KeywordMatch] = []

    frontier = _match_text_once(compiled, base_folded, base_folded, visited)
    for item in frontier:
        visited.add(item.entry_id)
        results.append(KeywordMatch(entry=item, recursion_depth=0, score=1.0))

    max_depth = (
        min(max(world_book.max_recursion_depth, 0), MAX_RECURSION_DEPTH_CAP)
        if world_book.recursive_scan
        else 0
    )
    accumulated_folded = base_folded

    for depth_step in range(1, max_depth + 1):
        if not frontier:
            break
        frontier_folded = "\n".join(item.content for item in frontier if item.content).casefold()
        if not frontier_folded:
            break
        accumulated_folded = f"{accumulated_folded}\n{frontier_folded}"
        newly_matched = _match_text_once(
            compiled,
            frontier_folded,
            accumulated_folded,
            visited,
        )
        if not newly_matched:
            break
        step_score = max(0.5, round(1.0 - depth_step * 0.05, 4))
        for item in newly_matched:
            visited.add(item.entry_id)
            results.append(KeywordMatch(entry=item, recursion_depth=depth_step, score=step_score))
        frontier = newly_matched

    return results


__all__ = [
    "AUTOMATON_CACHE_MAXSIZE",
    "MAX_RECURSION_DEPTH_CAP",
    "AutomatonCacheStats",
    "CompiledBookAutomaton",
    "KeywordMatch",
    "ScannableEntry",
    "clear_automaton_cache",
    "compute_content_digest",
    "estimate_token_count",
    "evaluate_selective_logic",
    "get_automaton_cache_stats",
    "get_or_compile_automaton",
    "invalidate_worldbook_cache",
    "scan_worldbook_entries",
]
