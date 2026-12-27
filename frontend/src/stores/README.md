# `frontend/src/stores` 目录契约

## 概述

C 端前端 Zustand v5 客户端状态管理目录。

## 接口契约

- `[uiStore.ts:useUiStore]`: 管理桌面侧栏折叠态（`sidebarCollapsed`）、沉浸阅读专注态（`immersiveFocus`）、右侧 Inspector 开关/宽度与活跃标签页（`inspectorTab`）。
- `[authStore.ts:useAuthStore]`: 管理 C 端访问/刷新令牌、当前登录用户资料快照、会话恢复（`bootstrapSession`）、安全登出与全局认证弹窗开关，并通过 `[authStore.ts:bindAuthHttpInterceptors]` 绑定 HTTP 401 单飞刷新钩子。
- `[chatRuntimeStore.ts:useChatRuntimeStore]`: 管理 SSE 高频流式对话瞬态（`streamingText` / `thinkingText` / `hitWorldbookIds` / `activeStreamId`），经 RAF 60fps 节流刷入并与 TanStack Query 历史消息缓存隔离。

## 核心不变量

- 服务端分页与详情实态统一由 TanStack Query 托管；流式高频增量严禁驱动消息历史或 DAG 画布整树重渲染。
- `inspectorWidth` 始终收敛于 `[INSPECTOR_MIN_WIDTH, INSPECTOR_MAX_WIDTH]` 闭区间。
