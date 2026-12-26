# 架构决策记录 (ADR 索引)

> **Owner**: Platform Architecture · **标准格式**: MADR（背景与动机 / 决策 / 备选方案与权衡对比 / 影响、代价与约束 / 复审触发条件）

本目录归档 **SpikeAI (叙梦 Naro) v2** 的核心架构裁决记录，决策背景与减法论证汇总见 [architecture-decisions.md](../reviews/architecture-decisions.md)。所有新增 ADR 必须在此表登记（受 `scripts/doc_governance_check.py` D5 强校验）。

| 编号 | 决策主题 | 状态 | 核心约束 |
| :--- | :--- | :--- | :--- |
| [ADR-0001](0001-单轨Alembic与双账号审计隔离.md) | 单轨 Alembic 迁移与双账号审计隔离 | 已采纳并生效 | 严禁运行期 `create_all`/动态 DDL；迁移账号建表并物理回收运行账号对 `audit_logs` 与资金账本的删改权 |
| [ADR-0002](0002-C端React19与四断点自适应架构.md) | C 端 React 19 与四断点自适应架构 | 已采纳并生效 | 暗夜暖金 Tokens + 3:4 电影感海报卡 + 四断点自适应壳层 + 统一右侧 Inspector，废除写死 `440px` 假手机壳 |
| [ADR-0003](0003-三段短事务SSE与CSO资金行锁账本.md) | 三段短事务 SSE 与 CSO 资金行锁账本 | 已采纳并生效 | SSE 推流期间零 DB 连接占用；`FOR UPDATE` 按 `user_id` 升序防死锁 + `Idempotency-Key` 幂等 + 只追加账本 |
| [ADR-0004](0004-可插拔叙事管线与多协议LLM网关.md) | 可插拔叙事管线与多协议 LLM 网关 | 已采纳并生效 | 确定性叙事装配管线 + OpenAI/Anthropic/Gemini/Ollama 统一流式适配 + `network_guard` 防 SSRF + `MultiFernet` 加密 |
| [ADR-0005](0005-单轨世界书pgvector与CSP安全沙箱.md) | 单轨世界书 `pgvector` 与 CSP 安全沙箱 | 已采纳并生效 | 单轨 `world_books` + Aho-Corasick + `pgvector` HNSW 混合召回；DOMPurify + 无 `allow-same-origin` `<iframe sandbox>` CSP 沙箱 |
| [ADR-0006](0006-前后台React19同构与OpenAPI单真源契约.md) | 前后台 React 19 同构与 OpenAPI 单真源契约 | 已采纳并生效 | `frontend/` 与 `admin/` 统一 React 19 + Tailwind CSS v4 + Zustand/Query，共享 `@spikeai/api-types` 唯一契约包 |

---

## 新增 ADR 模板

新建 `docs/adr/00XX-<简短中文标题>.md` 时统一遵循以下章节结构：

```markdown
# ADR-00XX：<决策标题>

* **状态**：提议中 | 已采纳并生效 | 已废止（由 ADR-00YY 替代）
* **决策方**：Platform Architecture / Security
* **关联模块**：`<精确路径列表>`

## 背景与动机
## 决策
## 备选方案与权衡对比
## 影响、代价与约束
## 复审触发条件
```
