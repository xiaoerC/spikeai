# 架构说明 (ARCHITECTURE)

> **Owner**: Platform Architecture & Tech Lead · **Status**: Active · **权威索引**: [docs/README.md](docs/README.md)

本文件描述 **SpikeAI (叙梦 Naro) v2** 全栈系统的整体拓扑、三端分层与模块边界、核心业务数据流以及不可违反的领域不变量。
工程守则与三层 Skills 路由见 [AGENTS.md](AGENTS.md)，安全与威胁模型见 [SECURITY.md](SECURITY.md)，贡献流程见 [CONTRIBUTING.md](CONTRIBUTING.md)，变更记录见 [CHANGELOG.md](CHANGELOG.md)。

---

## 1. 系统拓扑与分层视图

```text
┌─────────────────────────────────────┐    ┌─────────────────────────────────────┐
│  frontend/ (@spikeai/frontend :5173)│    │  admin/ (@spikeai/admin :3000)      │
│  React 19 + TS + Tailwind CSS v4    │    │  React 19 + Ant Design 5 + TW v4    │
│  Zustand v5 + TanStack Query v5     │    │  Zustand v5 + TanStack Query v5     │
│  @xyflow/react (DAG) + CSP Sandbox  │    │  @tanstack/react-table + 动态 RBAC  │
│  四断点自适应壳层 + 统一 Inspector  │    │  模型渠道治理 + 审核 + 审计台       │
└──────────────────┬──────────────────┘    └──────────────────┬──────────────────┘
                   │ 共享唯一类型契约: packages/api-types     │
                   │ (src/openapi.d.ts ← backend OpenAPI)     │
                   │ HTTP / SSE (/api/v1/*)                   │ HTTP (/api/v1/admin/*)
                   │ aud="spikeai:client"                     │ aud="spikeai:admin"
                   └────────────────────┬─────────────────────┘
                                        ▼
┌────────────────────────────────────────────────────────────────────────────────┐
│  backend/ (spikeai-backend :8080) · Python >= 3.12 (uv) + FastAPI              │
│  api/v1/       ← C 端业务路由与 SSE 推流端点 + Admin 隔离管理路由              │
│  core/         ← 双端 JWT 守卫, 动态 RBAC, network_guard (SSRF),               │
│                  MultiFernet 加密, 流式对象代理, 统一信封/错误码, 限流         │
│  services/     ← 角色卡 V2/V3 编解码, DAG 剧情树, 可插拔叙事管线,              │
│                  多协议 LLM 网关 (OpenAI/Anthropic/Gemini/Ollama),             │
│                  单轨世界书混合召回, CSO 资金行锁账本                          │
│  models/       ← SQLAlchemy 2.0 Async ORM + 单轨 Alembic (backend/migrations/) │
└──────────┬────────────────────────────┬────────────────────────────┬───────────┘
           │ asyncpg 单连接池           │ redis-py (hiredis)         │ minio-py 流式代理
           ▼                            ▼                            ▼
┌────────────────────────┐   ┌────────────────────────┐   ┌──────────────────────┐
│ PostgreSQL 16 +        │   │ Redis 7 (:6379)        │   │ MinIO (:9000/:9001)  │
│ pgvector (:5432)       │   │ · 令牌黑名单 & 版本    │   │ · 角色卡 PNG / 头像  │
│ · 双账号权限隔离       │   │ · 分级限流 & 幂等锁    │   │ · 背景图 / 音频资产  │
│ · HNSW 向量索引        │   │ · SSE Abort 中断总线   │   │ · 禁止浏览器直连     │
│ · 当前迁移基线: 0000   │   └────────────────────────┘   └──────────────────────┘
└────────────────────────┘
```

---

## 2. 三端分层与模块边界

1. **C 端沉浸式交互应用 (`frontend/` · `:5173`)** — 详见 [ADR-0002](docs/adr/0002-C端React19与四断点自适应架构.md)：
   * **视觉与布局**：暗夜暖金（Obsidian Noir × Warm Amber）Design Tokens，3:4 电影感海报卡，纯白主 CTA；摒弃写死 `440px` 移动端假壳，采用四断点自适应壳层（Mobile / Tablet / Desktop / Wide）与统一右侧 Inspector 面板（承载角色档案、世界书命中、剧情分支 DAG 与会话设置）。
   * **状态分层**：服务端实态统一归 TanStack Query v5；UI 与 SSE 打字机高频瞬态归 Zustand v5（隔离高频 Token 更新避免整树重渲染）；严禁在视图层直接拼装 `fetch` 或手写平行接口 DTO。
   * **安全渲染**：角色卡富文本先经 `DOMPurify.sanitize()` 净化，自定义状态栏 HTML 全部隔离在无 `allow-same-origin` 的 `<iframe sandbox>` + 严格 CSP 沙箱内（[ADR-0005](docs/adr/0005-单轨世界书pgvector与CSP安全沙箱.md)）。
2. **运营管理后台 (`admin/` · `:3000`)** — 详见 [ADR-0006](docs/adr/0006-前后台React19同构与OpenAPI单真源契约.md)：
   * 与 C 端保持 React 19 + Vite 6 + Tailwind CSS v4 + Zustand v5 + TanStack Query v5 同构技术栈，UI 组件库采用 Ant Design 5（`@ant-design/v5-patch-for-react-19` + `<StyleProvider layer>` + `App.useApp()`），全面接入 `@spikeai/api-types`。
   * 聚焦运营核心域：管理员认证与动态 RBAC、模型渠道 MultiFernet 加密管理、角色卡内容审核、用户钱包调账审批与不可篡改审计检索。
3. **异步后端控制与叙事引擎 (`backend/` · `:8080`)**：
   * 坚持单一 FastAPI 异步控制面 + 单一 `asyncpg` 连接池，避免过早拆分为高运维成本的微服务网格。
   * **分层约束**：`api/v1/` 仅负责路由绑定、鉴权依赖注入、Pydantic 入参校验与统一信封包装；业务逻辑与事务边界全部收敛在 `services/`；ORM 实体仅定义在 `models/`；跨横切安全机制收敛于 `core/`。
4. **单真源跨端契约包 (`packages/api-types/`)** — 详见 [ADR-0006](docs/adr/0006-前后台React19同构与OpenAPI单真源契约.md)：
   * 后端 FastAPI OpenAPI Schema 为全仓唯一接口真相源，经 `pnpm run gen:api-types` 自动产出 `packages/api-types/src/openapi.d.ts`，同时供 `frontend/` 与 `admin/` 强类型消费，受 `scripts/gates.py static` 自动校验零漂移。

---

## 3. 核心业务数据流与领域不变量

1. **三段短事务 SSE 与多协议叙事管线（[ADR-0003](docs/adr/0003-三段短事务SSE与CSO资金行锁账本.md) · [ADR-0004](docs/adr/0004-可插拔叙事管线与多协议LLM网关.md)）**：
   * **Stage 1（短事务准入）**：鉴权 → 幂等键校验 → `FOR UPDATE` 锁定钱包并预冻结最大预估额度 → 立即 `COMMIT` 释放数据库连接。
   * **Stage 2（无 DB 连接流式生成）**：可插拔叙事管线依次执行 `CharacterCardLoader → WorldBookHybridRecall → HistoryBudgetTrim → RegexPreProcess → MultiProtocolGateway`（统一适配 OpenAI / Anthropic / Gemini / Ollama SSE 协议）→ 推送结构化 SSE 事件（详见 [contract-and-sse.md](docs/api/contract-and-sse.md)），同时监听 Redis Abort 频道随时优雅中止上游请求。
   * **Stage 3（短事务清算）**：在独立短事务中落盘消息节点与 DAG 父子指针、按真实 Token 用量扣费、原路退回冻结差额（或失败全额解冻）并写入只追加资金账本。
2. **CSO 资金账本与双账号审计不变量（[ADR-0001](docs/adr/0001-单轨Alembic与双账号审计隔离.md) · [ADR-0003](docs/adr/0003-三段短事务SSE与CSO资金行锁账本.md)）**：
   * 余额永不为负；多账户行锁严格按 `user_id` 升序加锁防死锁；写请求强制 `Idempotency-Key`。
   * 数据库严格执行双账号隔离：`POSTGRES_MIGRATION_USER` 执行 Alembic 单轨迁移（当前处于 Phase 0 干净基座 `0000`，待 Phase 1 生成首版迁移，详见 [data-dictionary.md](docs/architecture/data-dictionary.md)），运行时 `POSTGRES_APP_USER` 对 `audit_logs` 与资金账本表在引擎层仅拥有 `SELECT / INSERT` 权限。
3. **单轨世界书混合召回不变量（[ADR-0005](docs/adr/0005-单轨世界书pgvector与CSP安全沙箱.md)）**：
   * 角色内嵌世界书与独立挂载世界书统一收敛为单轨 `world_books` / `world_book_entries` 模型；先以 `pyahocorasick` 完成 O(N) 确定性关键词扫描，再结合 `pgvector` HNSW 余弦召回并按 Token 预算截断；Embedding 服务不可用时平滑降级为纯关键词 + 常驻条目召回，绝不阻塞主对话。
4. **SillyTavern V2/V3 无损编解码与对象存储流式代理**：
   * 完整兼容 V2 (`chardata` / `chara`) 与 V3 (`chara_card_v3`) 角色卡 PNG `tEXt`/`iTXt` 块编解码，强制限制单文件与单 Chunk 字节上限防 DoS；MinIO 仅绑定本机/内网，一切上传与读取经后端流式代理并校验魔数与摘要。

---

## 4. 关键架构文档索引

* 技术栈与依赖基线：[docs/architecture/tech-stack.md](docs/architecture/tech-stack.md)
* 数据库现态字典与迁移基线：[docs/architecture/data-dictionary.md](docs/architecture/data-dictionary.md)
* 统一响应信封、错误码与 SSE 协议：[docs/api/contract-and-sse.md](docs/api/contract-and-sse.md)
* 架构决策记录（ADR-0001..0006）：[docs/adr/README.md](docs/adr/README.md)
* v2 总体规划与架构减法裁决：[docs/designs/v2-master-plan.md](docs/designs/v2-master-plan.md) · [docs/reviews/architecture-decisions.md](docs/reviews/architecture-decisions.md)
