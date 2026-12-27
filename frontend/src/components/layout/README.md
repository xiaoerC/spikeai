# `frontend/src/components/layout` 目录契约

## 概述

C 端四断点自适应暗夜暖金主壳层组件目录。

## 接口契约

- `[AppShell.tsx:AppShell]`: 四断点响应式导航壳层（`< 768px` 顶栏登录态与底部 5-Tab 安全区导航栏、`768px–1279px` 自动收起 `64px` 图标轨、`>= 1280px` 可折叠 `224px` 桌面侧栏），集成 5 大真实导航（发现/对话/创作/历史/我的）、登录态与实时星元余额展示、`/` 快捷全局搜索事件派发以及沉浸专注模式。

## 核心不变量

- 主内容区保持流体自适应（`min-w-0 flex-1`），严禁硬锁窄屏宽度。
- 所有导航与操作控件统一使用 `[../primitives/Button.tsx:Button]` 原语或 React Router `Link`，移动端底部栏适配 `env(safe-area-inset-bottom)`。
- 仅在已登录态下订阅 `[../../services/userWalletApi.ts:fetchWalletBalance]`，未登录点击触发 `[../../stores/authStore.ts:useAuthStore]` 的认证弹窗。

## 副作用

- 读写 `[../../stores/uiStore.ts:useUiStore]` 的折叠态、专注态与检视面板状态，订阅 `[../../stores/authStore.ts:useAuthStore]` 登录态，监听全局 `/` 键盘快捷键并派发 `naro:focus-market-search` 自定义事件。

## 验证方式

- `pnpm --filter @spikeai/frontend run lint:ui`
- `pnpm --filter @spikeai/frontend run test:e2e:smoke`
