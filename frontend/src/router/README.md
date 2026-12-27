# `frontend/src/router` 目录契约

## 概述

C 端前端 React Router 7 路由表装配目录，按核心业务特性执行代码分片懒加载。

## 接口契约

- `[index.tsx:router]`: 挂载 `[../components/layout/AppShell.tsx:AppShell]` 四断点主壳层与 `[../components/feedback/ErrorBoundary.tsx:RouteErrorFallback]` 异常降级边界，装配角色广场（`/`）、角色详情（`/characters/:characterId`）、角色创作工坊（`/studio`、`/studio/:characterId`）、历史会话（`/history`）、个人与 CSO 钱包中心（`/profile`）及对话入口（`/chat`、`/chat/:sessionId`）。

## 核心不变量

- 未知路径统一回落至 `/` 角色广场，杜绝死链白屏与未落库假页面。

## 副作用

- 绑定浏览器 History API 监听路径变化。
