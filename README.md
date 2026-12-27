# SpikeAI (叙梦 Naro) v2

> 沉浸式 AI 角色互动、分支剧情推演与创作者社区全栈系统 —— 基于前后台同构 **React 19**、**FastAPI 异步控制面**、**三段短事务 SSE**、**单轨世界书 `pgvector` 混合召回**与 **CSO 资金行锁账本** 构建。

当前项目已完成 **v2 全栈重构升级（Phase 0–5，数据库单轨迁移 `0001–0002`，共 29 张核心表与 99 条 OpenAPI 端点）**：异步后端核心引擎、C 端 React 19 社区与沉浸式对话工作台、以及 Admin React 19 + Ant Design 5 动态 RBAC 9 大运营治理模块均已实现真联调（零假 Mock 页面），详见 [docs/STATUS.md](docs/STATUS.md)。

---

## 仓库拓扑

```text
spikeai/
├── frontend/                   # C 端应用：React 19 + TS + Vite 6 + Tailwind CSS v4 + Zustand v5 + TanStack Query v5 (:5173)
├── admin/                      # 运营后台：React 19 + TS + Vite 6 + Ant Design 5 + Tailwind CSS v4 (:3000)
├── backend/                    # 异步后端：FastAPI (Python >= 3.12, uv) + SQLAlchemy 2.0 Async + Alembic + pgvector (:8080)
├── packages/
│   └── api-types/              # 前后台共享唯一 OpenAPI TypeScript 类型契约包 (@spikeai/api-types)
├── docker/                     # 本机基础设施编排：PostgreSQL 16 (pgvector) / Redis 7 / MinIO
├── scripts/                    # 唯一权威门禁 (gates.py)、OpenAPI 导出、卫生检查与文档防漂移校验
├── security/                   # 供应链漏洞受控时效豁免清单 (audit-allowlist.json)
├── docs/                       # 文档中心：现状、接手指南、ADR (0001–0006)、架构、契约、运维与 v2 总规划
└── .agents/                    # 跨端通用 Skills（backend / frontend / admin 各设物理隔离 Skills）
```

---

## 核心技术特性

* **前后台 React 19 同构与 OpenAPI 单真源**：C 端采用暗夜暖金（Obsidian Noir × Warm Amber）四断点自适应壳层与统一右侧 Inspector；运营后台采用 Ant Design 5 + `<StyleProvider layer>`；两端共享 `@spikeai/api-types` 自动生成类型，杜绝手工 DTO 漂移。
* **三段短事务 SSE 与多协议 LLM 网关**：流式对话期间零数据库连接占用，配合 Redis 中断总线与可插拔叙事管线，统一适配 OpenAI / Anthropic / Gemini / Ollama 协议。
* **单轨世界书与安全沙箱**：`pyahocorasick` 确定性关键词扫描 + PostgreSQL `pgvector` HNSW 语义混合召回；角色卡富文本经 DOMPurify 净化，自定义状态栏隔离运行于无 `allow-same-origin` 的 `<iframe sandbox>` + 严格 CSP 沙箱。
* **CSO 金融级安全底座**：双端独立 JWT 密钥与 `aud` 隔离、悲观行锁按 `user_id` 升序防死锁、强 `Idempotency-Key` 幂等、双账号数据库权限物理防篡改审计日志、`network_guard` 防 SSRF 与 `MultiFernet` 密钥零停机轮换。

---

## 快速启动

```bash
# 1. 复制环境变量并按需修改占位口令
cp .env.example .env

# 2. 启动本机 Docker 基础设施 (PostgreSQL 16 + pgvector / Redis 7 / MinIO)
docker compose --env-file .env -f docker/docker-compose.yml up -d

# 3. 同步后端与前后台 Monorepo 依赖
uv sync --project backend
pnpm install

# 4. 启动三端开发服务 (:8080 / :5173 / :3000)
uv run --project backend uvicorn app.main:app --reload --port 8080
pnpm dev:frontend
pnpm dev:admin

# 5. 同步前后端 OpenAPI 类型契约并运行全仓权威门禁
pnpm run gen:api-types
uv run --project backend python scripts/gates.py all
```

---

## 权威文档导航

* 工程规范与三层 Skills 路由：[AGENTS.md](AGENTS.md)
* 系统架构与领域不变量：[ARCHITECTURE.md](ARCHITECTURE.md)
* 安全架构与威胁模型：[SECURITY.md](SECURITY.md)
* 贡献指南与门禁流：[CONTRIBUTING.md](CONTRIBUTING.md)
* 变更记录：[CHANGELOG.md](CHANGELOG.md)
* 文档中心索引：[docs/README.md](docs/README.md) · 现状总览：[docs/STATUS.md](docs/STATUS.md) · 研发接手指南：[docs/HANDOFF.md](docs/HANDOFF.md)
* API 信封与 SSE 协议：[docs/api/contract-and-sse.md](docs/api/contract-and-sse.md) · 部署与安全运维：[docs/operations/production-runbook.md](docs/operations/production-runbook.md)

---

## 许可协议

本项目遵循 [MIT License](LICENSE) 协议开源。
