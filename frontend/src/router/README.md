# `frontend/src/router` 目录契约

## 概述

C 端前端 React Router 7 路由表装配目录。

## 接口契约

- `[index.tsx:router]`: 挂载 `[../components/layout/AppShell.tsx:AppShell]` 主壳层、`[../views/home/HomePage.tsx:HomePage]` 首页与 `[../components/feedback/ErrorBoundary.tsx:RouteErrorFallback]` 异常降级边界。

## 核心不变量

- 未知路径统一回落至 `/` 首页，杜绝死链白屏。

## 副作用

- 绑定浏览器 History API 监听路径变化。

## 验证方式

- `pnpm --filter @spikeai/frontend run typecheck`
