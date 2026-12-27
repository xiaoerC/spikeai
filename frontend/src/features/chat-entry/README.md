# `frontend/src/features/chat-entry` 目录契约

## 概述

C 端对话入口视图模块（承接 `/chat` 与 `/chat/:sessionId`），直连真实会话详情与最近活跃会话列表，无静态模拟数据。

## 接口契约

- `[ChatEntryPage.tsx:ChatEntryPage]`: 叙事对话入口页面，按路由参数分发至会话实态视图或最近活跃会话网格，未登录态呈现登录引导。
- `[SessionDetailStage.tsx:SessionDetailStage]`: 选定会话详情与侧边会话切换器组件，展示角色信息、活跃分支、挂载世界书与消息统计。
