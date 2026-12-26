# `frontend/src/stores` 目录契约

## 概述

C 端前端 Zustand v5 客户端状态管理目录。

## 接口契约

- `[uiStore.ts:useUiStore]`: 管理桌面侧栏折叠态（`sidebarCollapsed`）、沉浸阅读专注态（`immersiveFocus`）、右侧 Inspector 开关/宽度与活跃标签页（`inspectorTab`）。

## 核心不变量

- 仅存放纯前端交互与视口布局状态；服务端持久化实体状态统一由 TanStack Query 托管。
- `inspectorWidth` 始终收敛于 `[INSPECTOR_MIN_WIDTH, INSPECTOR_MAX_WIDTH]` 闭区间。

## 副作用

- 仅更新内存态 Zustand Store，无网络或磁盘 I/O。

## 验证方式

- `pnpm --filter @spikeai/frontend run test:unit`
