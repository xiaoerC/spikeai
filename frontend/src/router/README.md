# `frontend/src/router` 目录契约

## 概述

C 端前端 React Router 7 路由表装配目录，按核心业务特性与社区模块执行代码分片懒加载。

## 接口契约

- `[index.tsx:router]`: 挂载 `[../components/layout/AppShell.tsx:AppShell]` 四断点主壳层与 `[../components/feedback/ErrorBoundary.tsx:RouteErrorFallback]` 异常降级边界，装配角色广场（`/`）、角色详情（`/characters/:characterId`）、社区风云榜（`/leaderboards`）、题材标签专题（`/tags`）、创作者公开主页（`/creators/:creatorId`）、公开设定与预设广场（`/plaza`）、角色创作工坊（`/studio`、`/studio/:characterId`）、历史续玩工作台（`/history`、`/character-cards`）、个人与 CSO 钱包中心（`/profile`）及三栏剧场对话工作台（`/chat`、`/chat/:sessionId`）。

## 核心不变量

- 未知路径统一回落至 `/` 角色广场，杜绝死链白屏与未落库假页面。
