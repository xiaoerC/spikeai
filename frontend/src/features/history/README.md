# `frontend/src/features/history` 目录契约

## 概述

C 端过往对话会话检索与管理中心模块，覆盖关键词筛选、归档切换、置顶排序、内联重命名与二次确认删除。

## 接口契约

- `[HistoryPage.tsx:HistoryPage]`: 对话会话管理主页面，对接 `fetchChatSessions`、`updateChatSession` 与 `deleteChatSession`，未登录态提供登录引导。
- `[SessionRowCard.tsx:SessionRowCard]`: 单条会话行卡片组件，展示角色头像与元统计，内置标题内联编辑及置顶/归档/删除操作栏。
