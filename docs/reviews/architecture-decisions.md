# SpikeAI v2 架构减法与关键裁决记录

> **Owner**: Platform Architecture · **Status**: Active · **关联 ADR**: [ADR-0001..0006](../adr/README.md) · **总规划**: [v2-master-plan.md](../designs/v2-master-plan.md)

本文档沉淀 **SpikeAI (叙梦 Naro) v2** 重构启动期的核心架构减法与工程裁决。开发全程严禁回退以下已裁决边界。

---

## 一、 裁决总览矩阵

| 裁决编号 | 主题 | 裁决结论 | 对应 ADR |
| :--- | :--- | :--- | :--- |
| **DEC-01** | **开发期零历史兼容包袱** | 彻底切割 v1 Vue 3 / UnoCSS / Element Plus 历史代码与遗留表结构，直接建设干净 v2 底座（迁移基线 `0000`），严禁为兼容旧数据堆砌双轨代码与补丁 | [ADR-0001](../adr/0001-单轨Alembic与双账号审计隔离.md) |
| **DEC-02** | **聚焦 7 大核心业务闭环** | 砍除一切非主链路周边噱头与过早抽象，将研发资源 100% 集中于认证审计、角色广场、分支对话、单轨世界书、沙箱状态栏、CSO 资金账本与运营后台 7 大闭环 | [v2-master-plan.md](../designs/v2-master-plan.md) |
| **DEC-03** | **彻底裁撤假 Mock 页面** | 严禁为了“菜单看起来完整”保留写死静态数组的假页面或无后端支撑的假按钮；每个前端/后台路由必须在对应 Phase 连真实 API 端到端闭环 | [STATUS.md](../STATUS.md) |
| **DEC-04** | **Admin 端同步重构为 React 19 + AntD 5** | 拒绝“C 端 React 19 + 后台 Vue 3”双框架割裂，两端全面同构 React 19 + Tailwind CSS v4 + Zustand/Query，共享 `@spikeai/api-types` 与同一套门禁工具链 | [ADR-0006](../adr/0006-前后台React19同构与OpenAPI单真源契约.md) |
| **DEC-05** | **废除 `440px` 假手机壳，落地四断点自适应** | 取消硬编码移动窄屏外壳，改为 Mobile / Tablet / Desktop / Wide 四断点自适应壳层 + 统一右侧 Inspector 工作台 | [ADR-0002](../adr/0002-C端React19与四断点自适应架构.md) |
| **DEC-06** | **三段短事务 SSE + 金融级 CSO 资金红线** | 彻底禁止流式推流持 DB 事务；钱包操作强制 `FOR UPDATE` 按 `user_id` 升序加锁、`Idempotency-Key` 幂等与双账号不可篡改账本 | [ADR-0003](../adr/0003-三段短事务SSE与CSO资金行锁账本.md) |
| **DEC-07** | **拒绝重框架黑盒，坚持确定性轻量核心** | 后端不引入 LangGraph/LangChain/独立向量库/微服务网格；采用单一 FastAPI + 单一 `asyncpg` 池 + 确定性叙事管线 + `pgvector` HNSW + 多协议轻适配器 | [ADR-0004](../adr/0004-可插拔叙事管线与多协议LLM网关.md) · [ADR-0005](../adr/0005-单轨世界书pgvector与CSP安全沙箱.md) |
| **DEC-08** | **内生安全前置至 Phase 0 门禁** | 双端独立 JWT 密钥（`PyJWT` 替代 `python-jose`）、`network_guard` 防 SSRF、`MultiFernet` 加密、DOMPurify + CSP Iframe 沙箱与 `scripts/gates.py` 门禁在 Phase 0 即锁定红线 | [SECURITY.md](../../SECURITY.md) |

---

## 二、 关键减法论证摘要

### 1. 为什么坚持“零兼容包袱 + 零假页面”？
* v1 存量代码中包含大量未联通后端的占位路由、静态 Mock 列表、混用的 Vue/Element 样式以及绕过迁移的运行期建表逻辑。若在旧壳上逐点修补，每次改动都要同时维护新旧双路径，代码熵增速度远超交付速度。
* 采用干净 Phase 0 底座（迁移基线 `0000`）后，每一次 Phase 提交都同时附带 Alembic 迁移、真实单测、OpenAPI 类型与文档更新，确保全仓始终处于可编译、可测试、可审计的真实健康态。

### 2. 为什么前后台必须同步 React 19 而非后台留用 Vue 3？
* 后台在 v2 本身需要围绕动态 RBAC、渠道 `MultiFernet` 治理、资金调账审批与不可篡改审计彻底重写，不存在“免费复用现成后台”的红利；
* 同构为 React 19 后，`frontend/`、`admin/` 与 `packages/api-types/` 共享 `pnpm` Workspace、Biome、`lint:ui`、Vitest 与 OpenAPI 契约管道，维护成本接近减半。

### 3. 为什么不引入 LangGraph / 独立向量库 / 多微服务？
* 角色互动平台的核心诉求是**确定性 SillyTavern 提示词装配、低首字延迟流式对话与强一致资金账本**，而非多 Agent 自治长作业调度；
* 单一 FastAPI 控制面 + PostgreSQL 16 (`pgvector`) + Redis 7 + MinIO 足以覆盖万级并发流式连接与毫秒级世界书混合召回，同时把本地开发与生产排障复杂度压到最低。

---

## 三、 后续演进防回退机制

* 以上全部裁决已固化进 [AGENTS.md](../../AGENTS.md) 领域红线、[`.opencodereview/rule.json`](../../.opencodereview/rule.json) 语义审查规则及 `scripts/gates.py` 自动化门禁；
* 如因业务规模质变需调整任一裁决，必须提交新的替代性 ADR 至 [docs/adr/README.md](../adr/README.md)，禁止在业务 PR 中静默突破边界。
