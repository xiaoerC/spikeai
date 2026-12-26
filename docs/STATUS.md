# 项目进度与现状总览 (STATUS)

> 本文档诚实记录 **SpikeAI (叙梦 Naro) v2** 的当前落地状态与下一阶段排期。严禁虚报未落库功能或堆叠假 Mock 占位页面。
> 架构与边界见 [ARCHITECTURE.md](../ARCHITECTURE.md)，接手手册见 [HANDOFF.md](HANDOFF.md)，完整路线图见 [v2-master-plan.md](designs/v2-master-plan.md)。

---

## 一、 一句话现状

**SpikeAI v2 当前处于 Phase 0 干净工程底座阶段**：全仓治理文档、ADR-0001..0006、三层隔离 Agent Skills、OpenCodeReview 领域语义红线、统一质量门禁（`scripts/gates.py`）、本机 Docker 基础设施编排（PostgreSQL 16 `pgvector` / Redis 7 / MinIO）与最小可运行三端底座（`frontend :5173` / `admin :3000` / `backend :8080` + `@spikeai/api-types`）已就绪；数据库当前处于干净基线 **`0000`**，尚未生成首版业务表迁移；**零假业务页面、零静态 Mock 数据**，7 大核心业务闭环将按 Phase 1–5 依次以真实全栈链路落库交付。

---

## 二、 阶段里程碑与 7 大核心闭环进度

| 阶段 | 范围与核心闭环 | 当前状态 | 关键交付与验收口径 |
| :--- | :--- | :--- | :--- |
| **Phase 0** | **工程基座、文档治理、三层 Skills 与质量门禁** | 进行中 / 底座就绪 | 顶层治理文档与 `docs/`、ADR-0001..0006、三层 Skills、`scripts/gates.py`、本机 Docker PG16/Redis/MinIO、前后台 React 19 + 后端 FastAPI 最小健康探针与 OpenAPI 类型链 |
| **Phase 1** | **闭环 1–2：双账号基线迁移、双端隔离认证、动态 RBAC、审计与角色卡广场** | 待启动 | 首版 Alembic 迁移与 `POSTGRES_APP_USER` 防篡改权限回收；C 端/Admin 双密钥 JWT；角色卡 V2/V3 PNG 编解码、MinIO 流式代理、角色广场与创作者基础表单 |
| **Phase 2** | **闭环 3：三段短事务 SSE、DAG 分支剧情树、可插拔叙事管线与多协议网关** | 待启动 | Stage 1/2/3 短事务流式引擎、Redis Abort 中断总线、OpenAI/Anthropic/Gemini/Ollama 适配器、`network_guard` SSRF 防护、`@xyflow/react` 分支树画布与统一右侧 Inspector |
| **Phase 3** | **闭环 4–5：单轨世界书 `pgvector` 混合召回与 CSP 安全沙箱** | 待启动 | `world_books` 单轨模型、`pyahocorasick` + HNSW 余弦混合召回与平滑降级、Regex 超时防护、DOMPurify + 无 `allow-same-origin` `<iframe sandbox>` 状态面板 |
| **Phase 4** | **闭环 6–7：CSO 双币钱包行锁账本与运营管理后台全闭环** | 待启动 | 星元/月华 `FOR UPDATE` 按 `user_id` 升序行锁、强幂等账本、SSE 预冻结/实扣/退差、悬挂冻结补偿；Admin 端渠道 `MultiFernet` 加密治理、审核队列、资金调账与审计日志台 |
| **Phase 5** | **全栈 E2E 回归、性能压测、安全审计与生产容器交付** | 待启动 | 全链路 Playwright 回归、SSE 并发与连接池压测、CSO 资金并发与双账号防篡改真 PG 集成验证、生产容器编排与发布清单 |

---

## 三、 当前已就绪底座清单

* **端口基线**：`backend :8080`、`frontend :5173`、`admin :3000`；基础设施仅绑定本机 `127.0.0.1`（PG `:5432` / Redis `:6379` / MinIO `:9000` & `:9001`）。
* **数据库基线**：迁移水位 `0000`（干净基座，未在代码中存在任何 `Base.metadata.create_all()` 或隐藏建表逻辑）。
* **工程治理**：
  * 唯一权威门禁：`scripts/gates.py`（`fast` / `static` / `test` / `build` / `hygiene` / `all`）
  * 单真源契约：`pnpm run gen:api-types` / `pnpm run check:api-types` → `packages/api-types/src/openapi.d.ts`
  * 语义审查规则：[`.opencodereview/rule.json`](../.opencodereview/rule.json)
  * 供应链时效豁免清单：[`security/audit-allowlist.json`](../security/audit-allowlist.json)

---

## 四、 严禁回退的 v2 基线原则

1. **零假页面**：禁止为制造“功能齐全假象”而提前拼接写死假数据的静态路由或假弹窗；每个菜单入口必须对应已落库可验的真实 API。
2. **零兼容包袱**：不保留任何 v1 Vue/UnoCSS/Element Plus 过渡桥接或旧表兼容字段（详见 [architecture-decisions.md](reviews/architecture-decisions.md)）。
3. **契约与文档同步**：每完成一个 Phase 的模型、路由或错误码变更，必须同步更新 [data-dictionary.md](architecture/data-dictionary.md)、[contract-and-sse.md](api/contract-and-sse.md) 与本文件，并保证 `scripts/gates.py hygiene` 全绿。
