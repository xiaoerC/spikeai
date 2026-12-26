# ADR-0006：前后台 React 19 同构与 OpenAPI 单真源契约

* **状态**：已采纳并生效
* **决策方**：Platform Architecture & Frontend Engineering
* **关联模块**：`pnpm-workspace.yaml`、`frontend/`、`admin/`、`packages/api-types/`、`scripts/gates.py`

## 背景与动机

v1 时代前后端协作与多端架构存在两处显著效率瓶颈：
1. 若 C 端升级至 React 19 而运营后台停留在 Vue 3 + Element Plus，将导致仓库同时维护两套组件范式、两套状态库、两套构建与测试工具链，跨端工程守卫（Biome / `lint:ui` / Vitest）和 AI Agent Skills 均须翻倍维护；
2. 前后端接口 DTO 若依靠手工编写 `types/*.ts`，一旦后端增删字段或调整枚举，前端与后台极易静默漂移，直到联调甚至上线才暴露运行时 `undefined` 崩溃。

## 决策

1. **前后台全面 React 19 同构（Workspace Monorepo）**：
   * 根目录通过 `pnpm-workspace.yaml` 统一管理 `frontend`（`@spikeai/frontend`）、`admin`（`@spikeai/admin`）与 `packages/*`（`@spikeai/api-types`）；
   * 两端统一采用 **React 19 + TypeScript + Vite 6 + Tailwind CSS v4 + Zustand v5 + TanStack Query v5 + Biome + Vitest**；
   * **按定位差异化选型 UI 层**：C 端使用暗夜暖金自研薄原语与无头组件库（追求电影感与交互自由度），Admin 端使用 **Ant Design 5**（配合 `@ant-design/v5-patch-for-react-19` + `@ant-design/cssinjs` `<StyleProvider layer>` + `App.useApp()`，优先中后台表单表格效率），并通过 CSS `@layer theme, base, antd, components, utilities;` 杜绝 Tailwind v4 与 AntD 优先级冲突。
2. **OpenAPI 单真源自动类型契约 (`@spikeai/api-types`)**：
   * 后端 FastAPI + Pydantic v2 为全仓唯一接口真相源；
   * 通过 `pnpm run gen:api-types` 自动从后端导出 OpenAPI Schema 并经 `openapi-typescript` 生成 `packages/api-types/src/openapi.d.ts`；
   * `frontend/` 与 `admin/` 均以 Workspace 依赖形式引用 `@spikeai/api-types`，严禁在业务代码内手写平行接口 DTO 副本；
   * `scripts/gates.py static` 强制执行 `pnpm run check:api-types` 零漂移校验，后端改契约未重新生成类型即阻断提交与 CI。

## 备选方案与权衡对比

| 备选方案 | 优点 | 淘汰原因 |
| :--- | :--- | :--- |
| **C 端用 React 19、后台保留 Vue 3 + Element Plus** | 后台短期看似不用重构 | v1 后台本身含大量假 Mock 页需要重写；双框架导致工具链、门禁脚本、测试基础设施与研发心智长期割裂。 |
| **改用 GraphQL 或 tRPC 替代 REST OpenAPI** | 端到端强类型体验好 | 后端为 Python FastAPI（非 Node 全栈），tRPC 不可用；GraphQL 对 SSE 流式推流、文件流式代理与缓存监控增加显著复杂度。 |
| **C 端与 Admin 端分别各自生成一份 `openapi.d.ts`** | 无需建 `packages/` 目录 | 两份生成产物易不同步且放大 Git Diff，抽离 `@spikeai/api-types` 共享包更简洁且零冗余。 |

## 影响、代价与约束

* **正向收益**：前后台工具链 100% 复用，工程门禁、测试夹具与契约类型一处维护全仓生效；后端字段变更在编译期立即触发前后台 `tsc --noEmit` 精准报错，大幅压缩联调成本。
* **代价**：后端开发者改动 Schema 或接口签名后，必须养成顺手运行 `pnpm run gen:api-types` 的工作流习惯（由 `gates.py` 自动化兜底提醒与阻断）。

## 复审触发条件

* 若未来需要对外开放独立第三方开发者 TypeScript/Python SDK，基于同一套 OpenAPI 规范在 `packages/` 下扩展生成对外 SDK，无需改变主仓单真源机制。
