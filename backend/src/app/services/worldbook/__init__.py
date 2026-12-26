"""单轨世界书 Aho-Corasick 扫描、pgvector 混合召回与 CRUD 领域服务包。

Usage:
    from app.services.worldbook import (
        WorldBookHit,
        WorldBookRecallResult,
        WorldBookService,
        recall_worldbooks,
    )
"""

from __future__ import annotations

from app.services.worldbook.retriever import (
    DEFAULT_TOKEN_BUDGET,
    SEMANTIC_MAX_DISTANCE,
    SEMANTIC_TOP_K,
    WorldBookHit,
    WorldBookRecallResult,
    recall_worldbooks,
)
from app.services.worldbook.scanner import (
    AUTOMATON_CACHE_MAXSIZE,
    MAX_RECURSION_DEPTH_CAP,
    AutomatonCacheStats,
    CompiledBookAutomaton,
    KeywordMatch,
    ScannableEntry,
    clear_automaton_cache,
    compute_content_digest,
    estimate_token_count,
    evaluate_selective_logic,
    get_automaton_cache_stats,
    get_or_compile_automaton,
    invalidate_worldbook_cache,
    scan_worldbook_entries,
)
from app.services.worldbook.worldbook_service import WorldBookService

__all__ = [
    "AUTOMATON_CACHE_MAXSIZE",
    "DEFAULT_TOKEN_BUDGET",
    "MAX_RECURSION_DEPTH_CAP",
    "SEMANTIC_MAX_DISTANCE",
    "SEMANTIC_TOP_K",
    "AutomatonCacheStats",
    "CompiledBookAutomaton",
    "KeywordMatch",
    "ScannableEntry",
    "WorldBookHit",
    "WorldBookRecallResult",
    "WorldBookService",
    "clear_automaton_cache",
    "compute_content_digest",
    "estimate_token_count",
    "evaluate_selective_logic",
    "get_automaton_cache_stats",
    "get_or_compile_automaton",
    "invalidate_worldbook_cache",
    "recall_worldbooks",
    "scan_worldbook_entries",
]
