# `frontend/src/features/plaza` 目录契约

## 概述

C 端「公开世界书与酒馆预设广场」（`/plaza`）特性目录，提供面向全站访客与登录用户的公开设定资源浏览、防抖检索、侧边抽屉只读检视与一键克隆复用能力。

## 接口契约

- `[PlazaPage.tsx:PlazaPage]`: 设定与预设广场主视图，支持「公开世界书」与「酒馆预设广场」双标签切换；公开世界书区提供防抖关键词检索、分页浏览、基于 `[../../components/primitives/AdaptiveSheet.tsx:AdaptiveSheet]` 的词条只读检视抽屉以及「拉取详情 → 创建个人副本 → 顺序复制词条」一键克隆流程；酒馆预设区展示全部启用态系统内置预设的采样参数与槽位/正则摘要，支持只读结构检视抽屉与一键克隆为个人可调参预设。

## 核心不变量

- 全模块 DTO 类型唯一源自 `@spikeai/api-types`，接口请求统一复用 `[../../services/communityApi.ts:fetchPublicSystemPresets]`、`[../../services/ecosystemApi.ts:fetchWorldBooks]`、`[../../services/ecosystemApi.ts:fetchWorldBookDetail]`、`[../../services/ecosystemApi.ts:createWorldBook]`、`[../../services/ecosystemApi.ts:createWorldBookEntry]` 与 `[../../services/ecosystemApi.ts:createTavernPreset]`。
- 严格遵循 C 端 UI 红线：零裸 `<button>`（全用 `[../../components/primitives/Button.tsx:Button]`）、零静态 `style={{`、零原生弹窗、零写死窄屏壳层、零显式 `any` 与零未净化 HTML 注入。
- 未登录用户点击克隆世界书或克隆预设时仅通过 `[../../stores/authStore.ts:useAuthStore]` 唤起登录弹窗，严禁发起未鉴权写请求；克隆成功后必须同步失效对应的 `queryKeys.worldbooks()` 或 `queryKeys.presets()` 缓存。

## 验证方式

- `pnpm --dir frontend exec biome check --write src/features/plaza`
- `pnpm --filter @spikeai/frontend run typecheck`
- `pnpm --filter @spikeai/frontend run lint:ui`
- `pnpm --dir frontend exec vitest run src/features/plaza/PlazaPage.test.tsx`
