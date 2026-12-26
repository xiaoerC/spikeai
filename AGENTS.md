# SpikeAI (叙梦 Naro) v2 · 工程规范与 Agent 协作指南 (AGENTS.md)

本文档定义 **SpikeAI (叙梦 Naro) v2** 全栈系统的核心开发守则、领域安全与架构红线、技术栈与端口基线、三层隔离 Agent Skills 路由、统一质量门禁以及 CodeGraph + OpenCodeReview 分层审查协作流。

架构总览见 [ARCHITECTURE.md](ARCHITECTURE.md)，威胁模型与安全边界见 [SECURITY.md](SECURITY.md)，贡献与提交流程见 [CONTRIBUTING.md](CONTRIBUTING.md)，演进历史见 [CHANGELOG.md](CHANGELOG.md)，文档中心见 [docs/README.md](docs/README.md)。

---

## 一、 核心行为守则 (Karpathy Guidelines)

1. **中文交互**：全流程使用中文与用户交流、编写文档、注释与排错汇报。
2. **思考先行与宁问勿猜**：需求模糊、接口契约存在分歧或涉及关键架构权衡时，先主动澄清再编码，严禁盲目臆测与静默拍板。
3. **极简主义**：优先编写最直接、清晰、易验证的工程代码，严禁无意义的过度抽象或提前引入未定范围的重框架。
4. **防御编程**：严禁静默捕获异常（空 `except:` / `catch {}` 或仅打日志返回伪成功默认值）；所有失败路径必须显式抛出规范错误码、回滚状态或记录审计日志。
5. **最小侵入**：精准修改任务直接涉及的文件，保留无关有效代码与注释，禁止无意义的大面积重构或无关格式化。
6. **强类型与源码现态注释铁律**：新增与修改的 Python/TS 代码必须补全完整类型标注与现态 Docstring；**源码注释与 Docstring 只写当前契约与设计约束原因，严禁写入日期日记、阶段批号或旧方案考古对比**（由 `scripts/gates.py hygiene` 强制拦截）。
7. **开发期零历史包袱（根因重构，禁止打补丁）**：v2 处于干净重构期，严禁为兼容 v1 遗留 Vue 结构、旧表结构或历史测试数据在下游堆叠兼容分支、启发式兜底与双轨补丁；上游契约缺陷直接根因修复并清理旧代码，零假 Mock 页面。
8. **不要重复造轮子（优先复用成熟方案）**：涉及 PNG 块解析、Aho-Corasick 自动机、SSE 帧解析、HTML 净化、DAG 自动排版、加密轮换等通用能力时，优先复用仓库现有实现与成熟开源库（优先 MIT / Apache-2.0 / BSD，严禁 AGPL/GPL 传染依赖）；仅在业务胶水或极简实现（`< 50` 行）时自研并说明取舍。

---

## 二、 SpikeAI 领域安全与架构红线 (Domain Hard Rules)

1. **三段短事务 SSE（严禁流式长事务）**：SSE 流式对话严禁在持有数据库 `AsyncSession` 事务期间等待上游 LLM 响应。必须拆分为三段短事务：① 鉴权 + 幂等占坑 + `FOR UPDATE` 预冻结余额后立即提交释放连接；② 无 DB 连接态执行叙事管线装配与多协议 LLM 推流（借 Redis Pub/Sub 支持跨实例 `Abort` 优雅中止）；③ 流结束（完成/中止/失败）后开启新短事务落盘消息、按实耗 Token 结算并原路退差。详见 [ADR-0003](docs/adr/0003-三段短事务SSE与CSO资金行锁账本.md)。
2. **CSO 资金悲观行锁、有序防死锁与不可变账本**：所有星元/月华余额变动必须使用 `SELECT ... FOR UPDATE` 悲观行锁，跨账户资金流转**强制按 `user_id` 升序加锁**杜绝循环死锁；写请求强制 `Idempotency-Key` 幂等键保护；余额绝对禁止为负，任何余额变动必须同事务写入只追加资金流水账本。
3. **双端独立 JWT 密钥与 `aud` 强隔离**：C 端使用 `JWT_CLIENT_SECRET` + `aud="spikeai:client"`，Admin 端使用 `JWT_ADMIN_SECRET` + `aud="spikeai:admin"`；双端签发与验签依赖物理隔离，强制校验 `aud`、`exp`、`token_version` 与 Redis 黑名单，杜绝 C 端令牌越权调用后台路由；统一使用 `PyJWT`（禁止新增脆弱的 `python-jose` 依赖）。
4. **SSRF `network_guard` 与 `MultiFernet` 密钥治理**：配置模型渠道 `base_url` 或发起任意受控外呼前必须经 `network_guard` 阻断私网/回环/云元数据段（受控白名单本地 Ollama 除外）并防范重定向绕过；渠道 API Key 经 `SPIKEAI_FERNET_KEYS`（`MultiFernet`）加密落库，支持零停机在线轮换，严禁明文回显或打入日志。
5. **DOMPurify + CSP Iframe HTML 安全沙箱**：角色卡富文本与自定义状态面板严禁裸用 `dangerouslySetInnerHTML`；轻量富文本必须先经严格白名单 `DOMPurify.sanitize()`；复杂状态面板（MVU / 自定义卡片 HTML）一律隔离渲染于无 `allow-same-origin` 组合的 `<iframe sandbox>` 并叠加严格 CSP（禁外联、禁 Cookie/Storage 访问），仅经受控 `postMessage` 通信。详见 [ADR-0005](docs/adr/0005-单轨世界书pgvector与CSP安全沙箱.md)。
6. **单轨 Alembic 迁移、双账号隔离与禁运行期 DDL**：全部表结构、索引、pgvector 扩展与权限回收脚本唯一纳入 `backend/migrations/` 单轨管理，严禁应用期 `Base.metadata.create_all()` 或动态 DDL；迁移账号 `POSTGRES_MIGRATION_USER` 负责建表并收回运行时账号 `POSTGRES_APP_USER` 对 `audit_logs` 及资金流水账本的 `UPDATE / DELETE / TRUNCATE / REFERENCES / TRIGGER` 权限。详见 [ADR-0001](docs/adr/0001-单轨Alembic与双账号审计隔离.md)。
7. **对象存储后端流式代理**：浏览器严禁直连 MinIO 或持有 S3 凭据；头像、背景与 SillyTavern PNG 角色卡均经 `backend` 流式校验大小上限（`MAX_UPLOAD_SIZE_MB`）、魔数与防超大 Chunk 攻击后安全存取。

---

## 三、 技术栈、端口锁定与作用域隔离

| 工程目录 | 包名 / 端口 | 核心技术栈与硬规范 | 包管理器 |
| :--- | :--- | :--- | :--- |
| `frontend/` | `@spikeai/frontend` · **`:5173`** | **React 19** + TypeScript + Vite 6 + **Tailwind CSS v4** + Zustand v5 + TanStack Query v5 + `@xyflow/react` + `dagre` + `eventsource-parser` + `dompurify`；暗夜暖金 Obsidian Noir × Warm Amber Tokens、四断点自适应壳层与统一右侧 Inspector；铁律：零裸 `<button>`、零静态 `style={{`、零 `alert/confirm`、零写死 `440px` 视口壳、零无净化 HTML 注入、API 类型唯一源自 `@spikeai/api-types` | `pnpm` |
| `admin/` | `@spikeai/admin` · **`:3000`** | **React 19** + TypeScript + Vite 6 + **Ant Design 5**（`@ant-design/v5-patch-for-react-19` + `<StyleProvider layer>` + `App.useApp()`）+ **Tailwind CSS v4**（`@layer theme, base, antd, components, utilities;`）+ Zustand v5 + TanStack Query v5 + `@tanstack/react-table`；动态 RBAC、渠道加密治理与不可篡改审计台；API 类型唯一源自 `@spikeai/api-types` | `pnpm` |
| `backend/` | `spikeai-backend` · **`:8080`** | **Python `>= 3.12`** + **FastAPI** + **SQLAlchemy 2.0 Async** + 单一 `asyncpg` 池 + Alembic 单轨迁移 + PostgreSQL 16 (`pgvector`) + Redis 7 + MinIO + Pillow + `pyahocorasick` + `PyJWT` + `MultiFernet`；严格开启 `mypy (strict=true)` 与 `ruff` | `uv` |
| `packages/api-types/` | `@spikeai/api-types` | 前后台共享唯一 OpenAPI TypeScript 类型真源（`src/openapi.d.ts`），由后端导出脚本自动生成并受门禁强检 | `pnpm` |

---

## 四、 三层隔离 Skills 路由表

各层 Skills 实行**严格作用域物理隔离**：后端 Skill 严禁混入 React/CSS 概念，前端/后台 Skill 严禁混入 SQLAlchemy/FastAPI 细节。

* **跨端通用 (`.agents/skills/`)**：`karpathy-guidelines`、`grill-me`、`diagnose`、`tdd`、`cso`、`open-code-review`、`setup-pre-commit`、`qa`、`design-review`、`sillytavern-card-spec`。
* **后端专属 (`backend/.agents/skills/`)**：
  * `fastapi-async-sqlalchemy`（SQLAlchemy 2.0 Async、三段短事务 SSE、行锁排序防死锁、单轨 Alembic 禁 `create_all`、`PyJWT` / `MultiFernet`）
  * `pgvector-worldbook-rag`（单轨 `world_books` + Aho-Corasick 毫秒级关键词触发 + `pgvector` HNSW 语义混合召回与安全降级）
* **C 端前端专属 (`frontend/.agents/skills/`)**：
  * `naro-design-system`（Obsidian Noir × Warm Amber Design Tokens、3:4 海报卡、纯白主 CTA、四断点自适应壳层与统一右侧 Inspector）
  * `react-tailwind-habits`（React 19 + Tailwind CSS v4 `@layer`、Flex/Grid + Gap、`@container`、零孤儿文件、单组件 `<= 450` 行）
  * `react-api-sse-state`（`@spikeai/api-types` 单真源、TanStack Query v5、Zustand v5 流式瞬态隔离、`eventsource-parser` + `AbortController`、DOMPurify + CSP Iframe 沙箱）
  * `react-flow-dag`（`@xyflow/react` + `dagre` 自动 DAG 剧情分支画布）
  * `frontend-ui-standards`（零裸 `<button>`、零静态 `style={{`、零 `alert/confirm`、零写死 `440px`、零无净化 `dangerouslySetInnerHTML`）
* **运营后台专属 (`admin/.agents/skills/`)**：
  * `react-antd-pro`（React 19 + Ant Design 5 兼容补丁、`<StyleProvider layer>`、`App.useApp()`、动态 RBAC 与审计表单闭环）
  * `react-tailwind-habits`（Tailwind CSS v4 层级顺序、Flex/Grid + Gap、特性内聚与单组件行数预算）
  * `frontend-ui-standards`（零裸 `<button>`、零静态 `style={{`、零 `alert/confirm`、闭合卡片与零无净化 HTML 注入）

---

## 五、 唯一权威质量门禁 (`scripts/gates.py`) 与文档防漂移

* **目录契约与文档防漂移**：核心架构、数据字典、API/SSE 契约、安全与运维文档受 `scripts/doc_governance_check.py`（D1–D6）强校验；`CHANGELOG.md`、顶层文档与 `docs/` 严禁出现本机绝对路径 URI、相对死链或与 ORM/Alembic 真实状态冲突的表数量/迁移号口径。
* **唯一权威门禁入口 (`scripts/gates.py`)**：

```bash
uv run --project backend python scripts/gates.py fast         # git 变更路由秒级快检 + 文档联动提醒
uv run --project backend python scripts/gates.py static       # ruff + mypy + typecheck + biome + lint:ui + openapi + security
uv run --project backend python scripts/gates.py test         # backend pytest + frontend/admin vitest
uv run --project backend python scripts/gates.py build        # packages/api-types + frontend + admin 生产构建
uv run --project backend python scripts/gates.py hygiene      # 现态注释、explicit any 棘轮、孤儿文件与文档防漂移 (D1–D5)
uv run --project backend python scripts/gates.py fast --agent # Agent 精简输出模式（全绿 1 行，失败仅输出去噪摘要）
uv run --project backend python scripts/gates.py all          # 全量门禁（等价于 CI）
```

支持 `--only backend|frontend|admin|packages` 定点排查。修改后端 Schema 或 API 路由后，须先运行 `pnpm run gen:api-types` 同步 `@spikeai/api-types` 再跑门禁。

---

## 六、 CodeGraph 与 L0 / L1 / L2 代码审查流

* **写前强制 CodeGraph 优先**：存在 `.codegraph/` 索引时，探索跨文件符号定义、调用链与重构影响面必须优先调用 `codegraph_explore` / `codegraph_impact`，避免无序串行盲读大量源码文件耗尽上下文。
* **写后分层审查（L0 / L1 / L2）**：
  * **L0（常规变更）**：运行 `scripts/gates.py fast --agent` 与受影响模块单测。
  * **L1（高风险变更靶向自审）**：改动涉及 `backend/src/app/{models,core}/`、`backend/migrations/`、资金钱包/SSE 流式对话/叙事管线/角色卡编解码、`frontend/src/{services,stores}/`、`admin/src/{services,stores}/` 或净增删行 `>= 300` 时，必须按 [.opencodereview/rule.json](.opencodereview/rule.json) 领域红线执行 5 问自审（三段短事务/隐式副作用、CSO 锁顺序与幂等、迁移可逆性与双账号权限、并发/连接与流资源释放、双端 JWT/SSRF/CSP 安全边界）。
  * **L2（里程碑异构复核）**：阶段里程碑合入前或用户明确要求时，执行 [scripts/ocr-review.ps1](scripts/ocr-review.ps1)（结合 [.opencodereview/rule.json](.opencodereview/rule.json)）执行独立语义审查。

---

## 七、 多 Agent 切片交付纪律

1. **严格文件写边界**：并发多 Agent 协作时，每个 Worker 仅允许修改任务单显式声明的 `allowedFiles` 范围，严禁跨边界顺手改写其他切片文件；接口契约变更由主协调者先落地 `backend` Schema 并同步 `@spikeai/api-types` 后再派发前端与后台切片。
2. **行预算与拆分铁律**：前端/后台单组件控制在 `<= 450` 行（硬上限 `500` 行），后端 Service 单文件控制在 `<= 550` 行（硬上限 `600` 行），单函数 `<= 150` 行；超限时立即按领域拆分为 `Main + Helper/SubPanel`，禁止堆砌巨型上帝组件。
3. **验证先于宣称**：任何切片交付前必须先跑通对应端定点检查（`ruff` / `mypy` / `pytest` / `tsc` / `biome` / `vitest`），合并后串行运行一次 `uv run --project backend python scripts/gates.py all --agent` 确认全绿，严禁仅凭“理论上应该没问题”汇报完成。
4. **本地端口与基础设施复用**：先检查本机 Docker 基础设施（PG `:5432` / Redis `:6379` / MinIO `:9000`）与三端端口（`:8080` / `:5173` / `:3000`）状态，已就绪则直接复用，禁止无故强杀用户正在使用的本地服务进程；详细排错流程见 [docs/HANDOFF.md](docs/HANDOFF.md)。
