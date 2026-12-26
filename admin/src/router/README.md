# `admin/src/router` 目录契约

## 概述

管理后台 React Router 7 路由表装配目录。

## 接口契约

- `[index.tsx:router]`: 挂载 `[../components/layout/AdminShell.tsx:AdminShell]` 壳层、`[../views/dashboard/DashboardPage.tsx:DashboardPage]` 系统总览页与 `[../components/feedback/ErrorBoundary.tsx:RouteErrorFallback]` 异常降级组件。

## 核心不变量

- 未知子路由统一回落至 `/` 系统总览页，避免 404 白屏。

## 副作用

- 绑定浏览器 History API 同步后台路由。

## 验证方式

- `pnpm --filter @spikeai/admin run typecheck`
