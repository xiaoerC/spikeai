# `admin/src/stores` 目录契约

## 概述

管理后台 Zustand v5 客户端界面状态管理目录。

## 接口契约

- `[uiStore.ts:useUiStore]`: 管理后台侧边栏折叠状态（`sidebarCollapsed`）与明暗主题模式（`themeMode`）。

## 核心不变量

- 仅维护管理台界面交互偏好；服务端运营数据统一交由 TanStack Query 管理。

## 副作用

- 仅更新内存 Zustand Store，无网络请求。

## 验证方式

- `pnpm --filter @spikeai/admin run test:unit`
