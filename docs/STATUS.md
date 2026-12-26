# 项目进度与现状总览 (STATUS)

> 本文档诚实记录 **SpikeAI (叙梦 Naro) v2** 的当前落地状态与下一阶段排期。严禁虚报未落库功能或堆叠假 Mock 占位页面。
> 架构与边界见 [ARCHITECTURE.md](../ARCHITECTURE.md)，接手手册见 [HANDOFF.md](HANDOFF.md)，完整路线图见 [v2-master-plan.md](designs/v2-master-plan.md)。

---

## 一、 一句话现状

**SpikeAI v2 已完成 Phase 0（工程治理与双前端 React 19 底座）与 Phase 1（后端安全基座、单轨 Alembic `0001`、双端认证、动态 RBAC、CSO 资金行锁账本与不可篡改审计）**：当前已落盘 **11 张核心表**（另含 2 张 RBAC 多对多关联表）与全套安全/资金/管理端强类型 API，并通过 `@spikeai/api-types` 自动导出 OpenAPI 3.1 唯一契约；所有业务端点均零假数据、零运行期 DDL，并通过 `scripts/gates.py all` 全量自动化门禁检验。

---

## 二、 阶段里程碑进度总表

| 阶段 | 范围与核心闭环 | 当前状态 | 关键交付与验收口径 |
| :--- | :--- | :--- | :--- |
| **Phase 0** | **工程基座、文档治理、三层 Skills 与质量门禁** | ✅ 已完成 | 顶层治理文档与 `docs/`、ADR-0001..0006、三层隔离 Skills、`scripts/gates.py`、`dev.py`、本机 Docker PG16/Redis/MinIO、React 19 前后台与 FastAPI 最小探针底座 |
| **Phase 1** | **后端安全基座、单轨迁移 `0001`、双端认证、动态 RBAC、CSO 账本与审计** | ✅ 已完成 | `PyJWT` 双端独立密钥与 `aud` 隔离 + Refresh 家族重放吊销；`MultiFernet` / `network_guard` SSRF / 限流 / 流式魔数代理；升序行锁 CSO 资金账本、防并发日签、防重放退款冲正；防提权 RBAC 与双账号不可篡改 `audit_logs`；单轨迁移 `0001` 与真 PG 16 集成测试套件 |
| **Phase 2** | **后端核心叙事领域重写 + OpenAPI 全量契约** | 待启动 | 角色卡与 SillyTavern V2/V3 PNG 编解码、三段短事务 SSE + 可插拔叙事管线、DAG 分支剧情树、多协议 LLM 网关、单轨世界书（Aho-Corasick + `pgvector` HNSW）、Mod 矩阵与酒馆持久化预设 |
| **Phase 3** | **C 端 React 19 四断点壳层与社区核心闭环** | 待启动 | 暗夜暖金 Design System、四断点 `AppShell` 与 `<AdaptiveSheet>`、认证弹窗、角色市场 3:4 海报流、双栏角色详情、双栏角色创作工坊、历史与个人钱包中心 |
| **Phase 4** | **C 端极致对话工作台与全生态真联调** | 待启动 | 三栏剧场专注态 + 统一右侧 Inspector、虚拟滚动 + `eventsource-parser` SSE + 节流 RAF 打字机 + CSP 沙箱、`@xyflow/react + dagre` 分支画布、6-Tab 状态机/38 变量/世界书/Mod/酒馆/TTS-BGM |
| **Phase 5** | **Admin React 19 + AntD 5 全模块与生产收官** | 待启动 | 9 大真联调后台模块（真大盘、动态 RBAC、财务冲正、审计日志、角色审核、多分支会话审计、多协议渠道与真沙盒、酒馆调音台）、三视口 Playwright E2E 与全量生产容器验收 |

---

## 三、 当前已就绪底座清单

* **端口基线**：`backend :8080`、`frontend :5173`、`admin :3000`；基础设施仅绑定本机 `127.0.0.1`（PG `:5432` / Redis `:6379` / MinIO `:9000` & `:9001`）。
* **数据库基线**：迁移范围 `0001–0001`（**11 张核心表** + 2 张关联表，运行时账号对 `audit_logs` 与 `wallet_transactions` 仅授 `SELECT, INSERT`）。
* **工程治理**：
  * 唯一权威门禁：`scripts/gates.py`（`fast` / `static` / `test` / `build` / `hygiene` / `all`）
  * 单真源契约：`pnpm run gen:api-types` / `pnpm run check:api-types` → `packages/api-types/src/openapi.d.ts`
  * 语义审查规则：[`.opencodereview/rule.json`](../.opencodereview/rule.json)
  * 供应链时效豁免清单：[`security/audit-allowlist.json`](../security/audit-allowlist.json)
