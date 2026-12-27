# `admin/src/router` 目录契约

## 概述

运营管理后台 React Router 7 路由表装配目录（含独立登录页与 9 大运营治理模块懒加载路由）。

## 接口契约

- `[index.tsx:router]`: 装配 `/login` 独立登录页与 `[../components/layout/AdminShell.tsx:AdminShell]` 主壳层下全部 9 大业务路由（运营大盘、组织与权限、C 端用户治理、角色卡审核、对话与分支运维、财务与账本、模型渠道治理、酒馆与世界书、安全审计日志），叠加 `[../components/auth/PermissionGuard.tsx:PermissionGuard]` 页面级 403 守卫与 `[../components/feedback/ErrorBoundary.tsx:RouteErrorFallback]` 异常降级组件。

## 核心不变量

- 业务路由全部采用 `React.lazy` 分包与 fail-closed 页面级权限校验。
- 未知子路由统一回落至 `/` 运营大盘，避免 404 白屏。

## 副作用

- 绑定浏览器 History API 同步后台路由。

## 验证方式

- `pnpm --filter @spikeai/admin run typecheck`
