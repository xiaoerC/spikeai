---
name: pgvector-worldbook-rag
description: SpikeAI v2 单轨世界书存储与混合召回规范：统一 world_books 模型、pyahocorasick 确定性关键词扫描、PostgreSQL pgvector HNSW 语义混合召回、Token 预算截断与安全降级。仅在处理 backend/ 目录 Python 代码时生效。
---

# 单轨世界书与 `pgvector` 混合召回规范

本规范仅适用于 `backend/` 世界书存储、检索与叙事管线注入逻辑。

---

## 一、 单轨存储模型原则

1. **严禁双轨并存**：角色卡导入的内嵌 `character_book` 与独立创建的全局世界书必须统一落入单轨 `world_books` + `world_book_entries`，通过关联表挂载至角色或会话，禁止在角色卡 JSON 中维护第二套平行检索逻辑。
2. **向量与索引规范**：
   * 由 Alembic 迁移统一启用 `CREATE EXTENSION IF NOT EXISTS vector;`；
   * 向量列采用 `pgvector.sqlalchemy.Vector(dim)` 并建立 `HNSW` 余弦距离索引（`vector_cosine_ops`）；
   * 向量记录须保存 `content_digest`（SHA-256），仅当条目文本变化时才异步触发重新向量化，避免无意义重复计费。

---

## 二、 四阶段混合召回流水线

世界书召回必须严格保持确定性、低延迟与严格 Token 预算控制：

1. **Phase A · 常驻条目（Constant）**：优先收集 `enabled = true` 且 `constant = true` 的核心设定条目。
2. **Phase B · Aho-Corasick 毫秒级精确触发**：
   * 使用 `pyahocorasick.Automaton` 对最近 `N` 轮对话文本（按扫描深度配置）执行 `O(text_len + matches)` 关键词扫描；
   * 支持 `selective = true` 二级关键词交集过滤；若开启递归触发，强制限制最大递归深度（如 `max_depth <= 3`）防止死循环；
   * 按 `(world_book_id, version)` 缓存已编译自动机，条目变更时刷新版本失效。
3. **Phase C · `pgvector` HNSW 语义增强召回**：
   * 仅对当前会话有效挂载且 `enabled = true` 的世界书范围执行过滤查询（先过滤 `world_book_id IN (...)` 与启用状态，防止跨角色/越权世界书泄露）：

```python
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


async def search_worldbook_vectors(
    db: AsyncSession,
    *,
    world_book_ids: list[UUID],
    query_vector: list[float],
    limit: int = 8,
    max_distance: float = 0.35,
) -> list[tuple[WorldBookEntry, float]]:
    """按授权世界书集合执行 pgvector 余弦距离检索。"""
    if not world_book_ids:
        return []
    distance_expr = WorldBookEntry.embedding.cosine_distance(query_vector)
    stmt = (
        select(WorldBookEntry, distance_expr.label("distance"))
        .where(
            WorldBookEntry.world_book_id.in_(world_book_ids),
            WorldBookEntry.enabled.is_(True),
            WorldBookEntry.embedding.is_not(None),
            distance_expr <= max_distance,
        )
        .order_by(distance_expr.asc())
        .limit(limit)
    )
    rows = (await db.execute(stmt)).all()
    return [(row[0], float(row[1])) for row in rows]
```

4. **Phase D · 合并去重、排序与预算截断**：
   * 按固定优先级合并去重：`Constant > Aho-Corasick 精确命中 > pgvector 语义命中`；
   * 同一优先级内按 `insertion_order` 升序排列；
   * 按剩余上下文 Token 预算贪心装入，超出预算立即截断并输出 `hit_worldbook_ids` 与 `truncated_count` 元信息供叙事管线审计与可观测上报。

---

## 三、 平滑安全降级铁律

* 当 Embedding 渠道未配置、配额耗尽、网络超时（建议单次 Embedding 请求超时 `<= 3.0s`）或目标条目尚未完成向量化时：
  * **严禁抛出未捕获异常中断主对话**；
  * 记录结构化 `logger.warning`（含 `world_book_ids` 与降级原因），自动平滑降级为「常驻条目 + Aho-Corasick 关键词召回」继续完成对话生成。
* 外部 Embedding 端点调用前同样必须经 `network_guard` 校验防 SSRF。
