# 项目进度与现状总览 (STATUS)

> 本文档诚实记录 **SpikeAI (叙梦 Naro) v2** 的当前落地状态与验收基线。严禁虚报未落库功能或堆叠假 Mock 占位页面。
> 架构与边界见 [ARCHITECTURE.md](../ARCHITECTURE.md)，接手手册见 [HANDOFF.md](HANDOFF.md)，完整路线图见 [v2-master-plan.md](designs/v2-master-plan.md)。

---

## 一、 一句话现状

**SpikeAI (叙梦 Naro) v2 全栈重构升级（Phase 0–5）已全面完成并全绿通过权威门禁**：后端落盘 **29 张核心表**（单轨迁移 `0001–0002`）与 **99 条强类型 OpenAPI 端点**；C 端（`:5173`）完成暗夜暖金四断点自适应社区与三栏剧场对话工作台全生态真联调；运营后台（`:3000`）完成 React 19 + Ant Design 5 动态 RBAC 壳层与 9 大核心运营治理模块，双端均通过真实 Chromium Playwright 冒烟与全仓门禁检验。

---

## 二、 阶段里程碑进度总表

| 阶段 | 范围与核心闭环 | 当前状态 | 关键交付与验收口径 |
| :--- | :--- | :--- | :--- |
| **Phase 0** | **工程基座、文档治理、三层 Skills 与质量门禁** | ✅ 已完成 | 顶层治理文档与 `docs/`、ADR-0001..0006、三层隔离 Skills、`scripts/gates.py`、`dev.py`、本机 Docker PG16/Redis/MinIO、React 19 前后台与 FastAPI 最小探针底座 |
| **Phase 1** | **后端安全基座、单轨迁移 `0001`、双端认证、动态 RBAC、CSO 账本与审计** | ✅ 已完成 | `PyJWT` 双端独立密钥与 `aud` 隔离 + Refresh 家族重放吊销；`MultiFernet` / `network_guard` SSRF / 限流 / 流式魔数代理；升序行锁 CSO 资金账本、防并发日签、防重放退款冲正；防提权 RBAC 与双账号不可篡改 `audit_logs`；单轨迁移 `0001` 与真 PG 16 集成测试套件 |
| **Phase 2** | **后端核心叙事与内容全领域引擎 + 后台运营 API + 迁移 `0002` + 全量 OpenAPI** | ✅ 已完成 | 18 张业务表增量迁移 `0002`（含 `pgvector` HNSW 索引）；SillyTavern V2/V3 PNG/JSON 无损编解码与流式代理；单轨世界书（Aho-Corasick + `pgvector` 安全降级）与付费 Mod 90/10 凭证矩阵；四协议加密 LLM 网关 + 防 ReDoS 酒馆引擎 + 鉴权 TTS；三段短事务 SSE + 6 步可插拔管线 + 6-Tab 状态机/38 变量 + 递归 CTE DAG 分支树；后台 6 大运营与沙箱路由及 `@spikeai/api-types` 全量契约导出 |
| **Phase 3** | **C 端 React 19 四断点壳层与社区核心闭环** | ✅ 已完成 | 暗夜暖金 Design System、四断点 `AppShell`（`/` 全局搜索快捷键与登录态星元徽标）与 `<AdaptiveSheet>`、全局 `<AuthModal>`、角色市场 3:4 海报流与三态标签筛选、双栏角色详情与 `<SafeHtml>` 序言/打赏/评论、双栏实时预览角色创作工坊与 ST V2/V3 导入导出、历史会话与均衡 Bento CSO 钱包中心，三视口 Playwright 实测零横向溢出 |
| **Phase 4** | **C 端极致对话工作台与全生态真联调** | ✅ 已完成 | 三栏剧场专注态 + 统一右侧可拖拽 Docked Inspector（移动 Vaul Sheet）、`@tanstack/react-virtual` 虚拟滚动 + `fetch + eventsource-parser + AbortController` SSE + RAF 60fps 瞬态隔离、`SandboxFrame`（无 `allow-same-origin` + 严格 CSP）、`@xyflow/react + dagre` 剧情分支画布、6-Tab 状态机、38 变量主控台、透明指标模型选择器、单轨世界书实时命中、Mod 付费激活矩阵、酒馆预设与 0.2s 正则沙箱、IndexedDB 增量快照与 TTS/BGM 音频条 |
| **Phase 5** | **Admin React 19 + AntD 5 全模块与生产收官** | ✅ 已完成 | 独立 Admin 鉴权与 401 单飞刷新、动态 fail-closed RBAC `AdminShell` 与懒加载路由守卫；9 大真联调模块（实时运营大盘、部门/角色/权限/管理员 RBAC、C 端用户治理与踢下线、角色卡纯文本安全审阅、分支感知只读对话审计、不可变资金账本与强幂等调账/冲正、多协议加密 LLM 渠道脱敏治理/密钥轮换/探活/沙箱、系统酒馆预设/0.2s 防 ReDoS 沙箱/全站世界书风控、不可篡改只读安全审计台）；Admin 18 项单测与双端真实 Chromium 冒烟通过 |

---

## 三、 当前已就绪底座清单

* **端口基线**：`backend :8080`、`frontend :5173`、`admin :3000`；基础设施仅绑定本机 `127.0.0.1`（PG `:5432` / Redis `:6379` / MinIO `:9000` & `:9001`）。
* **数据库基线**：迁移范围 `0001–0002`（**29 张核心表** + 2 张关联表，运行时账号对 `audit_logs` 与 `wallet_transactions` 仅授 `SELECT, INSERT`）；幂等初始化入口 `backend/scripts/seed_init.py`。
* **生产容器编排**：[`docker/docker-compose.prod.yml`](../docker/docker-compose.prod.yml)、[`docker/nginx.frontend.conf`](../docker/nginx.frontend.conf)（SSE 路径独立关闭 `proxy_buffering`）与 [`docker/nginx.admin.conf`](../docker/nginx.admin.conf)。
* **工程治理**：
  * 唯一权威门禁：`scripts/gates.py`（`fast` / `static` / `test` / `build` / `hygiene` / `all`）
  * 单真源契约：`pnpm run gen:api-types` / `pnpm run check:api-types` → `packages/api-types/src/openapi.d.ts`（99 paths / 291 schemas）
  * 语义审查规则：[`.opencodereview/rule.json`](../.opencodereview/rule.json)
  * 供应链时效豁免清单：[`security/audit-allowlist.json`](../security/audit-allowlist.json)
