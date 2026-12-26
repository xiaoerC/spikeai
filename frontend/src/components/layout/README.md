# `frontend/src/components/layout` 目录契约

## 概述

C 端四断点自适应暗夜暖金主壳层组件目录。

## 接口契约

- `[AppShell.tsx:AppShell]`: 四断点响应式导航壳层（`< 768px` 底部 5-Tab 导航栏、`768px–1279px` 自动收起 `64px` 图标轨、`>= 1280px` 可折叠 `224px` 桌面侧栏、沉浸专注态隐藏外框与流体主内容区）。

## 核心不变量

- 主内容区保持流体自适应（`min-w-0 flex-1`），严禁硬锁窄屏宽度。
- 所有导航与控制按钮统一使用 `[../primitives/Button.tsx:Button]` 原语，移动端底部栏适配 `env(safe-area-inset-bottom)`。

## 副作用

- 读写 `[../../stores/uiStore.ts:useUiStore]` 中的折叠态、专注态与检视面板开关，并驱动 React Router 导航。

## 验证方式

- `pnpm --filter @spikeai/frontend run lint:ui`
- `pnpm --filter @spikeai/frontend run test:e2e:smoke`
