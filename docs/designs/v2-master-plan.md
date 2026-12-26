# SpikeAI (叙梦 Naro) v2 总体架构与 Phase 0–5 实施路线图

> **Owner**: Platform Architecture & Tech Lead · **Status**: Active · **权威索引**: [docs/README.md](../README.md) · **当前进度**: [docs/STATUS.md](../STATUS.md)

本文档作为 **SpikeAI v2** 的持久化总规划蓝图，定义产品聚焦的 7 大核心业务闭环、三端工程架构标准以及 Phase 0 至 Phase 5 的分阶段实施路径与验收门禁。

---

## 一、 产品目标与 7 大核心业务闭环

SpikeAI v2 围绕沉浸式 AI 角色互动与分支剧情社区，摒弃边缘功能堆砌与假 Mock 占位，聚焦端到端真闭环的 7 大业务域：

1. **双端隔离认证、动态 RBAC 与不可篡改审计**：C 端用户会话与 Admin 运营会话双 JWT 密钥 + `aud` 物理隔离；后台动态权限码授权；所有敏感操作落不可篡改双账号 `audit_logs`。
2. **角色卡广场与创作工坊（SillyTavern V2/V3）**：角色发现流（3:4 电影感海报卡）、标签与检索、PNG `tEXt`/`iTXt` 无损导入导出、创作者编辑发布与 MinIO 后端流式代理。
3. **沉浸式分支对话引擎与多协议 LLM 网关**：三段短事务 SSE 流式打字机、DAG 剧情树（`@xyflow/react` + `dagre`）与消息变体切换、可插拔叙事管线、OpenAI/Anthropic/Gemini/Ollama 统一流式适配与 Redis 中断总线。
4. **单轨世界书与混合记忆检索**：内嵌与独立世界书统一单轨模型、`pyahocorasick` 确定性关键词触发 + `pgvector` HNSW 语义混合召回、Token 预算控制与无 Embedding 平滑降级。
5. **富文本叙事渲染与 CSP 安全沙箱**：受控 Regex 叙事后处理、严格白名单 `DOMPurify` 净化与无 `allow-same-origin` 的 `<iframe sandbox>` + 严格 CSP 状态面板沙箱。
6. **CSO 双币钱包与金融级资金账本**：星元/月华双币体系、`SELECT ... FOR UPDATE` 按 `user_id` 升序防死锁、`Idempotency-Key` 强幂等、只追加资金流水账本、SSE 预冻结/实扣/退差与超时悬挂补偿。
7. **运营管理后台全闭环**：React 19 + Ant Design 5 管理台，覆盖渠道 `MultiFernet` 加密治理与 `network_guard` 探活、角色卡内容审核、用户与钱包调账二次确认、动态角色授权及审计检索。

---

## 二、 总体架构约束一览

详细权衡与约束全部沉淀于 [ADR-0001..0006](../adr/README.md)：

* **存储与迁移**：PostgreSQL 16 (`pgvector`) + Redis 7 + MinIO；单轨 Alembic 迁移禁运行期 DDL，双账号物理防篡改（[ADR-0001](../adr/0001-单轨Alembic与双账号审计隔离.md)）。
* **C 端交互架构**：React 19 + Tailwind CSS v4 + Obsidian Noir × Warm Amber Tokens + 四断点自适应壳层 + 统一右侧 Inspector（[ADR-0002](../adr/0002-C端React19与四断点自适应架构.md)）。
* **流式与资金架构**：三段短事务 SSE（推流期间 0 DB 连接）+ 悲观行锁按序加锁 + 强幂等不可变账本（[ADR-0003](../adr/0003-三段短事务SSE与CSO资金行锁账本.md)）。
* **AI 引擎架构**：确定性 5 阶段叙事管线 + 多协议 LLM 异步适配器 + `network_guard` 防 SSRF + `MultiFernet` 加密（[ADR-0004](../adr/0004-可插拔叙事管线与多协议LLM网关.md)）。
* **记忆与沙箱安全**：单轨 `world_books` + Aho-Corasick + `pgvector` HNSW + DOMPurify & CSP Iframe 沙箱（[ADR-0005](../adr/0005-单轨世界书pgvector与CSP安全沙箱.md)）。
* **前后台同构与契约**：`pnpm` Workspace Monorepo 统一管理 `frontend`、`/admin` 与 `@spikeai/api-types` 单真源契约包（[ADR-0006](../adr/0006-前后台React19同构与OpenAPI单真源契约.md)）。

---

## 三、 Phase 0–5 实施路线图与验收门槛

### Phase 0：工程基座、文档治理、三层 Skills 与质量门禁（当前阶段）
* **目标**：建立干净、可自动校验的工程地基（迁移基线 `0000`），杜绝后续阶段返工。
* **核心产出**：
  * 全套顶层治理文档（[AGENTS.md](../../AGENTS.md)、[ARCHITECTURE.md](../../ARCHITECTURE.md)、[SECURITY.md](../../SECURITY.md)、[CONTRIBUTING.md](../../CONTRIBUTING.md)、[CHANGELOG.md](../../CHANGELOG.md)、[README.md](../../README.md)）与 `docs/` 文档中心；
  * 三层隔离 Agent Skills（`backend` / `frontend` / `admin`）与 OCR v2 语义红线（[`.opencodereview/rule.json`](../../.opencodereview/rule.json)）；
  * 本机 Docker Compose（PG 16 `pgvector` / Redis 7 / MinIO）、`scripts/gates.py` 权威门禁、`packages/api-types` 同步管道及三端最小健康可运行壳层。
* **出口门禁**：`scripts/gates.py all` 全绿，零死链、零假页面。

### Phase 1：认证隔离、双账号首版迁移、审计与角色卡广场（闭环 1–2）
* **目标**：跑通从数据库双账号建表到角色卡完整导入/浏览/发布的真实业务闭环。
* **核心产出**：
  * 首版 Alembic 迁移（用户、管理员、动态 RBAC、不可篡改 `audit_logs`、角色卡与媒体资产表，附双账号权限回收与 `downgrade()`）；
  * 双端独立 JWT 认证（`PyJWT` + `token_version` + Redis 限流与黑名单）；
  * SillyTavern V2/V3 PNG 无损编解码（含防 Chunk 炸弹单测）与 MinIO 后端流式代理；
  * C 端四断点自适应壳层、暗夜暖金角色广场（3:4 海报卡）、详情页与创作者导入/发布页；Admin 端登录、动态 RBAC 守卫与角色审核列表。
* **出口门禁**：真 PG 双账号防篡改测试通过、双端跨端 JWT 拦截测试通过、`data-dictionary.md` 与 `openapi.d.ts` 同步全绿。

### Phase 2：三段短事务 SSE、DAG 分支剧情与多协议网关（闭环 3）
* **目标**：实现生产级高并发流式对话体验与可视化剧情树。
* **核心产出**：
  * 会话与 DAG 消息树（含变体兄弟节点）迁移与服务；
  * 多协议 LLM 网关（OpenAI / Anthropic / Gemini / Ollama）+ `network_guard` SSRF 防护 + `MultiFernet` 渠道密钥管理；
  * 可插拔叙事管线 + 三段短事务 SSE 推流引擎 + Redis Abort 优雅中止；
  * C 端沉浸对话室（Zustand 流式打字机瞬态隔离、`eventsource-parser` + `AbortController`）与右侧统一 Inspector 内嵌 `@xyflow/react` + `dagre` DAG 剧情树画布。
* **出口门禁**：流式期间数据库连接占用为 0 校验通过、中途 Abort 与上游异常回归单测全绿。

### Phase 3：单轨世界书 `pgvector` 混合召回与 CSP 安全沙箱（闭环 4–5）
* **目标**：补齐高质量长篇世界观记忆引擎与安全富文本/状态面板渲染能力。
* **核心产出**：
  * 单轨 `world_books` / `world_book_entries` 与 `pgvector` HNSW 索引迁移；
  * `pyahocorasick` 关键词自动机 + `pgvector` 余弦混合召回引擎与 Embedding 故障降级策略；
  * 叙事正则处理器（含超时防 ReDoS）；
  * C 端统一 `<SandboxFrame />`（DOMPurify 轻量富文本 + 无 `allow-same-origin` `<iframe sandbox>` + 严格 CSP 状态面板）与世界书编辑器/Inspector 命中面板。
* **出口门禁**：混合召回命中率与降级单测通过、XSS / 沙箱逃逸安全测试用例全绿。

### Phase 4：CSO 双币钱包账本与运营管理后台全闭环（闭环 6–7）
* **目标**：完成金融级计费闭环与运营全功能治理台。
* **核心产出**：
  * 双币钱包、预冻结占坑、不可篡改资金流水账本迁移与 `CHECK (>= 0)` 约束；
  * `FOR UPDATE` 按 `user_id` 升序加锁、`Idempotency-Key` 幂等、SSE 预冻结/实扣/退差与超时悬挂冻结补偿任务；
  * Admin 端模型渠道 `MultiFernet` 治理与探活、用户封禁与资金调账二次确认审批、不可篡改审计日志检索与看板；C 端钱包中心与账单流水。
* **出口门禁**：高并发双击扣费与互转防死锁压测通过、资金账本不可篡改真 PG 测试通过、CSO 安全审查无 Blocker。

### Phase 5：端到端回归、压测加固与生产交付
* **目标**：完成生产级上线准备与安全封版。
* **核心产出**：
  * 核心用户旅程（注册/广场/导入/对话/分支/世界书/扣费/后台审核与调账）Playwright 端到端回归；
  * SSE 并发与数据库短连接压测、供应链漏洞审计（`security/audit-allowlist.json`）、生产容器编排与 `MultiFernet` 轮换演练；
  * 正式发布 `v2.0.0` 里程碑与文档全量校验通过。

---

## 四、 关键风险与前置缓解策略

| 风险项 | 影响面 | 前置缓解策略 |
| :--- | :--- | :--- |
| **流式连接与计费竞态导致连接池打爆或资损** | 核心对话与钱包 | Phase 2 即按 ADR-0003 落地三段短事务骨架，Phase 4 接入真实行锁账本并配并发压测与超时解冻补偿 |
| **角色卡自定义 HTML 引发主站 XSS 窃密** | C 端用户会话 | Phase 3 强制双层沙箱（DOMPurify + 无 `allow-same-origin` Iframe CSP）并纳入 `lint:ui` 与 OCR v2 红线 |
| **前后台接口契约与文档随迭代发生漂移** | 全栈联调与可维护性 | `scripts/gates.py` 强制卡点 `check:api-types` 与 `doc_governance_check.py`（D1–D5） |
| **多 Agent 并发开发产生文件冲突或巨型组件** | 研发吞吐与代码质量 | 严格执行 `allowedFiles` 切片写边界、单组件 `<= 450` 行预算与合并后串行 `gates.py all` |
