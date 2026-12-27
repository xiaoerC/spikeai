# `frontend/src/stores` 目录契约

## 概述

C 端前端 Zustand v5 客户端状态管理目录。

## 接口契约

- `[uiStore.ts:useUiStore]`: 管理桌面侧栏折叠态（`sidebarCollapsed`）、沉浸阅读专注态（`immersiveFocus`）、右侧 Inspector 开关/宽度与活跃标签页（`inspectorTab`）。
- `[authStore.ts:useAuthStore]`: 管理 C 端访问/刷新令牌、当前登录用户资料快照、会话恢复（`bootstrapSession`）、安全登出与全局认证弹窗开关，并通过 `[authStore.ts:bindAuthHttpInterceptors]` 绑定 HTTP 401 单飞刷新钩子。

## 核心不变量

- 服务端分页与详情实态统一由 TanStack Query 托管；本目录仅管理客户端交互态与令牌会话态。
- `inspectorWidth` 始终收敛于 `[INSPECTOR_MIN_WIDTH, INSPECTOR_MAX_WIDTH]` 闭区间。
