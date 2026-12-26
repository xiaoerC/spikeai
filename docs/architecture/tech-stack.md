# SpikeAI v2 技术栈与工程治理基线

> **权威性说明**：本文档定义 SpikeAI (叙梦 Naro) v2 全栈系统的锁定技术栈、包管理边界与依赖红线。当前后端全量核心域已落盘（29 张核心表，数据库单轨迁移范围 `0001–0002`），架构决策依据见 [ADR-0001..0006](../adr/README.md)。

---

## 一、 核心业务环节技术选型与合规边界

| 业务环节 | v2 锁定选型 | 选型理由与合规红线 |
| :--- | :--- | :--- |
| **C 端沉浸式前端 (`:5173`)** | React 19 + TypeScript + Vite 6 + Tailwind CSS v4 + Zustand v5 + TanStack Query v5 + `@xyflow/react` + `dagre` | 统一前后台 React 19 生态；暗夜暖金四断点自适应 + 统一右侧 Inspector；零 AGPL 依赖 |
| **运营管理后台 (`:3000`)** | React 19 + TypeScript + Vite 6 + Ant Design 5（`@ant-design/v5-patch-for-react-19` + `<StyleProvider layer>`）+ Tailwind CSS v4 + `@tanstack/react-table` | 中后台表单/表格/权限开发效率高；通过 CSS `@layer` 与 Tailwind v4 无冲突共存 |
| **前后端类型契约** | FastAPI OpenAPI 3.1 + `openapi-typescript` → `@spikeai/api-types` | 唯一接口真相源，受 `scripts/gates.py static` 强制零漂移校验 |
| **异步后端控制面 (`:8080`)** | Python `>= 3.12` (`uv`) + FastAPI + SQLAlchemy 2.0 Async + `asyncpg` + Alembic + Pydantic v2 | 单一异步连接池 + 三段短事务 SSE；严禁同步阻塞驱动与运行期 DDL |
| **世界书与向量混合召回** | `pyahocorasick` + PostgreSQL 16 `pgvector` (HNSW 余弦索引) | 单库原子权限过滤 + 毫秒级关键词/语义混合召回；Embedding 故障自动安全降级 |
| **SillyTavern 角色卡编解码** | Pillow (`tEXt` / `iTXt` 无损块读写) + Pydantic v2 严格防腐校验 | 1:1 兼容 V2 (`chara`) 与 V3 (`chara_card_v3`) 规范；强制限制像素与 Chunk 字节防 DoS |
| **认证、加密与 SSRF 防护** | `PyJWT`（双密钥 + `aud` 隔离）+ `cryptography.fernet.MultiFernet` + Argon2id/scrypt/bcrypt + 自研 `network_guard` | 废弃历史脆弱的 `python-jose`；支持渠道密钥零停机轮换；私网与云元数据硬拦截 |
| **富文本与状态栏沙箱** | `dompurify` + 无 `allow-same-origin` 的 `<iframe sandbox>` + 严格 CSP | 在保留角色卡状态面板沉浸交互的同时彻底隔绝主站 XSS 盗号 |

---

## 二、 分层技术栈明细

### 1. 异步后端 (`backend/` · `:8080`)
* **运行时与构建**：Python `>= 3.12` + **`uv`** + `hatchling`；严格启用 `mypy (strict=true)` 与 `ruff`。
* **Web 与通信**：`fastapi`、`uvicorn[standard]`、`pydantic`、`pydantic-settings`、`python-multipart`、`httpx`（事件循环级共享异步连接池，用于多协议 LLM 流式网关）。
* **存储与迁移**：`sqlalchemy[asyncio]` + `asyncpg` + `alembic`（单轨迁移 `0001–0002`）+ `pgvector` + `redis[hiredis]` + `minio`（流式代理）。
* **领域与安全库**：`pillow`、`pyahocorasick`、`regex`、`PyJWT`、`cryptography`（`MultiFernet`）。
* **严禁引入依赖**：同步数据库驱动（`psycopg2` / 同步 `psycopg`）、重型黑盒编排框架（`langgraph` / `langchain` 全家桶）、已废弃存在安全隐患的 `python-jose`（存量过渡清理完即彻底移除）、AGPL 传染协议组件。

### 2. C 端前端 (`frontend/` · `:5173`)
* **核心栈**：React 19 + TypeScript + Vite 6 + Tailwind CSS v4 + `pnpm`。
* **状态与数据**：`@tanstack/react-query@^5`（服务端实态）+ `zustand@^5`（UI 与 SSE 高频打字机瞬态）+ `@spikeai/api-types`（唯一契约）+ `eventsource-parser`（基于 `fetch` + `ReadableStream` + `AbortController` 的 SSE 消费）。
* **交互与渲染**：`react-router@^7`、无头原语（Radix UI / Vaul）、`lucide-react`、`@xyflow/react` + `dagre`（剧情分支 DAG 画布）、`dompurify`（严格白名单净化）+ 受控 CSP `<iframe sandbox>`。
* **质量工具**：Biome（格式化 + Lint）+ `tsc --noEmit` + Vitest + `lint:ui`（零裸 `<button>` / 零静态 `style={{` / 零 `alert/confirm` / 零写死 `440px`）。

### 3. 运营管理后台 (`admin/` · `:3000`)
* **核心栈**：React 19 + TypeScript + Vite 6 + **Ant Design 5** + `@ant-design/v5-patch-for-react-19` + `@ant-design/cssinjs` + Tailwind CSS v4 + `pnpm`。
* **状态与数据**：`@tanstack/react-query@^5` + `zustand@^5` + `@tanstack/react-table` + `@spikeai/api-types`。
* **样式分层**：`src/styles/index.css` 首行固定 `@layer theme, base, antd, components, utilities;`，根组件强制包裹 `<StyleProvider layer>` 与 `<App>`，反馈统一经 `App.useApp()`。

### 4. 共享契约包 (`packages/api-types/`)
* 通过根目录 `pnpm run gen:api-types` 自动从 `backend` OpenAPI Schema 生成 `packages/api-types/src/openapi.d.ts` 并统一导出，同时作为 `@spikeai/frontend` 与 `@spikeai/admin` 的工作区依赖。

### 5. 基础设施 (`docker/`)
* `pgvector/pgvector:pg16`（启用 `vector` 扩展 + `POSTGRES_MIGRATION_USER` / `POSTGRES_APP_USER` 双账号隔离）。
* `redis:7-alpine`（令牌黑名单 / 版本号缓存 / 分级限流 / 幂等锁 / SSE Abort 频道）。
* `minio/minio`（绑定 `127.0.0.1` 或隔离内网，全经 `backend` 流式代理）。

---

## 三、 质量门禁与治理工具链

* **唯一权威入口**：`scripts/gates.py`（`fast` / `static` / `test` / `build` / `hygiene` / `all`）。
* **文档防漂移**：`scripts/doc_governance_check.py`（D1–D6），确保 ORM/迁移现态、接口契约、索引完整度与 Markdown 相对链接零漂移。
* **代码知识图谱与语义复核**：CodeGraph（`codegraph.json`）+ OpenCodeReview（[`.opencodereview/rule.json`](../../.opencodereview/rule.json)）。
