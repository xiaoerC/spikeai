# 变更记录 (CHANGELOG)

格式遵循 [Keep a Changelog 1.1.0](https://keepachangelog.com/zh-CN/1.1.0/) 与语义化版本（SemVer）。

---

## [Unreleased]

### Added
- **Phase 6 & 社区生态扩展闭环（`backend/` + `frontend/` + `dev.py`）**：
  - 新增 `local ⇄ remote` 双环境档案切换器（`scripts/env_profiles.py` 与 `dev.py env` / `infra-down`）及仅限开发态的幂等演示播种脚本 `backend/scripts/seed_demo.py`（支持环境变量经 `MultiFernet` 加密接入外部 LLM 渠道，严禁明文入库）。
  - 后端扩展真实聚合接口与社区控制面（OpenAPI 升级至 `106 paths / 311 schemas`）：角色广场分区计数与热门标签、收藏/作者名/UUID 精确筛选、设定字数、不可变账本打赏榜、评论排序与等级/打赏徽标、近 7 日对话活跃统计，以及 `/api/v1/community/{leaderboards,creators/{id},tags,presets}`。
  - C 端全面对标并超越竞品体验：落地顶部剧情/绅士视觉分区条、单行高密度筛选与 5 大分组三态抽屉、重塑 3:4 海报卡与「加载更多」、`/` 全局搜索命令弹窗与持久化偏好设置弹窗、`/history`（及 `/character-cards`）续玩 Hero 卡 + 本周 7 日柱状图 + 时间线/海报网格双视图、详情页无同源 CSP `<SandboxFrame>` 交互序幕与真实打赏榜、以及对话阅读字号/遮罩联动。
  - 补齐 4 大真实社区扩展闭环：社区风云榜（`/leaderboards`）、全站题材与标签专题（`/tags`）、创作者公开主页（`/creators/:creatorId`）及公开单轨世界书与系统酒馆预设广场（`/plaza`，支持在线检视与一键克隆复用）。
- **Phase 5 · 运营后台 React 19 + Ant Design 5 全 9 大核心模块与生产收官 (`admin/`)**：
  - 落地 Admin 独立会话鉴权底座（`adminAuthStore` 独立存储键 `spikeai_admin_session_v2`、401 单飞刷新、`AdminLoginPage` 与 `AdminChangePasswordModal`）、全量消费 `@spikeai/api-types` 的 38 端点强类型服务层及 fail-closed 动态 RBAC 主壳层 `AdminShell` 与页面/按钮双级 `<PermissionGuard>`。
  - 落地 9 大真联调业务模块：实时 SQL 聚合运营大盘与近 7 日趋势、组织部门树/动态角色权限树/只读权限目录/管理员维护、C 端用户档案与踢下线治理、角色卡纯文本安全审阅与上下架审核（零 `dangerouslySetInnerHTML`）、分支感知只读对话审计、不可变资金账本与强幂等人工调账/单次防重放反向冲正、多协议加密 LLM 渠道治理（API Key 只写不回显 + `MultiFernet` 在线密钥轮换 + 安全探活 + 规范化模型目录 + 真实对话沙箱）、系统酒馆预设/0.2s 防 ReDoS 正则沙箱/全站世界书风控，以及严格只读不可篡改安全审计日志检索台。
  - 清理旧占位视图 `admin/src/views/`，修正 `lint-ui-standards.mjs` 精确拦截原生弹窗与静态 `Modal.*` 同时允许 `App.useApp()` 实例；补充 18 项 Admin Vitest 单测并通过双端真实 Chromium Playwright 冒烟及全量生产构建与权威门禁验收。
- **Phase 4 · C 端极致沉浸对话工作台与全生态真联调 (`frontend/`)**：
  - 落地基于 `fetch` + `ReadableStream` + `eventsource-parser` + `AbortController` 的 6 事件结构化 SSE 客户端、RAF 60fps 节流高频瞬态 `chatRuntimeStore`（与 TanStack Query 历史缓存物理隔离，卸载与切换自动中止调用 `/stop`）及基于 `idb-keyval` 的增量 IndexedDB 快照缓存。
  - 落地 `<SandboxFrame />`（`<iframe sandbox="allow-scripts">` 禁 `allow-same-origin` + `default-src 'none'` 严格 CSP + `event.source` 与实例令牌双向校验高度同步）与记忆化 `MessageBlockRegistry`（思考链折叠、上下文追踪徽标、代码块复制、自定义状态栏沙箱隔离）。
  - 落地三栏剧场对话工作台（`@tanstack/react-virtual` 动态虚拟滚动 ~855px 阅读列、IME 组合态安全发送栏、TTS/BGM 音频条卸载清理）与统一右侧可拖拽调宽 Docked Inspector（移动端切换 Vaul BottomSheet），完整集成 6-Tab 纯语义状态机、38 项主控变量编辑器、透明实时指标模型选择器、`@xyflow/react + dagre` 剧情分支 DAG 画布、单轨世界书实时命中与召回调试、Mod 付费购买与激活优先级矩阵及酒馆预设/0.2s 安全正则沙箱。
  - 扩展至 48 项前端 Vitest 单测并通过包含模拟 SSE 推流与无同源 CSP 沙箱断言的四场景 Playwright 实测。
- **Phase 3 · C 端 React 19 四断点自适应壳层与社区核心闭环 (`frontend/`)**：
  - 完善暗夜暖金基础交互原语（`Input`、`Textarea`、`Select`、`Badge`、`SurfaceCard`、`Skeleton`、`EmptyState`、`ConfirmDialog`、`SafeHtml` 优先原生 Sanitizer API 回退严格白名单 `DOMPurify` Fragment）与全量消费 `@spikeai/api-types` 的强类型业务 API 层（含 401 单飞静默刷新与 `Idempotency-Key` 幂等保护）。
  - 升级四断点 `AppShell`（Mobile 底部 5-Tab + 安全区、Tablet 64px 图标轨、Desktop 224px 可折叠侧栏、`/` 全局快捷搜索与登录态星元余额徽标）与全局自适应 `<AuthModal />`（登录、邀请码注册、全端吊销改密，零硬编码凭据）。
  - 落地 3:4 电影感角色广场（`@container` 海报卡片、三态标签筛选器、分类/排序/关注筛选）、双栏角色详情页（`<SafeHtml>` 序言、备用开场白开聊、点赞/收藏/评分/真实粉丝数关注、90/10 打赏弹窗与楼中楼评论）、双栏实时预览角色创作工坊（流式代理封面上传、SillyTavern V2/V3 PNG/JSON 导入导出、个人作品抽屉）、历史对话中心及均衡 Bento Grid 个人与 CSO 钱包中心（7 天连续签到与不可变流水账本）。
  - 补充 22 项前端 Vitest 单测并通过三视口（`390×844` / `768×1024` / `1440×900`）Playwright 零横向溢出实测。
- **Phase 2 · 后端核心叙事与内容全领域引擎及管理后台运营 API（迁移 `0002`）**：
  - 新增 18 张业务表（全站共 29 张核心表 + 2 张 RBAC 多对多关联表）与可逆单轨 Alembic 迁移 `0002_narrative_and_content_tables.py`（含 `world_book_entries` 的 `pgvector` HNSW 余弦部分索引与运行时账号 DML 授权）。
  - 落地 SillyTavern V2/V3 PNG (`tEXt`/`iTXt`) 与 JSON 无损编解码、像素/Chunk 防炸弹保护、防 IDOR 角色市场/互动/打赏及流式图片代理。
  - 落地单轨世界书（Aho-Corasick 版本化缓存自动机 + `pgvector` HNSW 混合召回与安全降级）与付费 Mod 升序双锁 90/10 购买及凭证强校验激活优先级矩阵。
  - 落地四协议加密 LLM 网关（OpenAI / Anthropic / Gemini / Ollama）、跨 Chunk `<think>` 解析器、实时可观测指标追踪、DB 持久化酒馆预设与 0.2s 防 ReDoS 安全正则沙箱，以及鉴权限流 TTS 合成。
  - 落地三段短事务 SSE 推流与 Redis Abort 优雅中止总线、6 步可插拔叙事管线、38 变量主控台、6-Tab 纯语义叙事状态机与流式 `<narrative_delta>` 零泄漏过滤器，以及基于 PostgreSQL `WITH RECURSIVE` 的 DAG 分支树（Fork / Switch / Truncate）。
  - 落地后台 6 大运营与沙箱模块（真实 SQL 聚合大盘、C 端用户治理与踢下线、角色审核、分支感知只读对话审计、`MultiFernet` 渠道加密/轮换/探活/沙箱、系统酒馆与世界书风控），离线导出 `@spikeai/api-types` 全量 OpenAPI 3.1 契约（99 paths / 291 schemas）。
- **Phase 1 · 后端安全基座、单轨迁移 `0001`、双端认证、动态 RBAC、CSO 账本与不可篡改审计**：
  - 落地首批 11 张核心表与 2 张多对多关联表及 `POSTGRES_APP_USER` 只追加防篡改权限回收，实现双端独立 `PyJWT` + Refresh 家族重放吊销、升序行锁 CSO 双币钱包与防重复冲正、防提权动态 RBAC 及脱敏审计日志。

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
