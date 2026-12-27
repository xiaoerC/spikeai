# `admin/src/stores` 目录契约

## 概述

运营管理后台 Zustand v5 状态管理目录。

## 接口契约

- `[uiStore.ts:useUiStore]`: 管理后台侧栏折叠态与明暗主题切换。
- `[adminAuthStore.ts:useAdminAuthStore]`: 管理后台独立令牌会话、动态 RBAC 权限码/菜单树与 fail-closed `hasPermission` 判定，并通过 `[adminAuthStore.ts:bindAdminAuthHttpInterceptors]` 绑定 401 单飞刷新与清理钩子。
