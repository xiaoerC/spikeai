# 变更记录 (CHANGELOG)

格式遵循 [Keep a Changelog 1.1.0](https://keepachangelog.com/zh-CN/1.1.0/) 与语义化版本（SemVer）。

---

## [Unreleased]

### Added
- 规划推进 Phase 1 核心业务域落地（双账号首版 Alembic 迁移、双端隔离认证与动态 RBAC、不可篡改审计与角色卡 V2/V3 广场），详见 [docs/designs/v2-master-plan.md](docs/designs/v2-master-plan.md)。

---

## [2.0.0-alpha.0] - v2 工程底座启动

### Added
- **顶层治理与文档中心基建**：
  - 建立 [AGENTS.md](AGENTS.md)、[ARCHITECTURE.md](ARCHITECTURE.md)、[SECURITY.md](SECURITY.md)、[CONTRIBUTING.md](CONTRIBUTING.md) 及完整 `docs/` 权威文档中心（[docs/README.md](docs/README.md)、[docs/STATUS.md](docs/STATUS.md)、[docs/HANDOFF.md](docs/HANDOFF.md)）。
  - 沉淀 6 篇核心架构决策记录（ADR-0001..0006）：单轨 Alembic 与双账号审计隔离、C 端 React 19 与四断点自适应架构、三段短事务 SSE 与 CSO 资金行锁账本、可插拔叙事管线与多协议 LLM 网关、单轨世界书 pgvector 与 CSP 安全沙箱、前后台 React 19 同构与 OpenAPI 单真源契约。
  - 归档 v2 架构减法裁决记录（[docs/reviews/architecture-decisions.md](docs/reviews/architecture-decisions.md)）与 Phase 0–5 总体实施路线图（[docs/designs/v2-master-plan.md](docs/designs/v2-master-plan.md)）。
- **三层隔离 Agent Skills 与语义审查规则**：
  - 全面落地后端（`backend/.agents/skills/`）、C 端前端（`frontend/.agents/skills/`）与运营后台（`admin/.agents/skills/`）三层隔离技能体系。
  - 升级 `.opencodereview/rule.json` 至 OCR v2 语义红线范式，聚焦三段短事务 SSE、CSO 资金行锁排序、双端 JWT 隔离、SSRF 防护、CSP Iframe 沙箱与 OpenAPI 契约一致性。
- **v2 全栈底座与质量门禁体系**：
  - 锁定本机开发端口基线（`frontend :5173`、`admin :3000`、`backend :8080`）与 `pnpm` Workspace Monorepo（`frontend`、`admin`、`packages/api-types`）。
  - 建立 `scripts/gates.py` 权威门禁框架与本机 Docker 基础设施编排（PostgreSQL 16 + `pgvector`、Redis 7、MinIO）；当前数据库处于干净基线 **`0000`**（无假表、无假 Mock 页面）。

### Changed
- 明确裁决零历史兼容包袱：彻底从 v1 Vue 3 + UnoCSS / Element Plus 迁移至前后台同构 **React 19 + TypeScript + Tailwind CSS v4**（Admin 端搭配 Ant Design 5），裁撤历史假 Mock 占位页面，聚焦 7 大核心业务闭环。
