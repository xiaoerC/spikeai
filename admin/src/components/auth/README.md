# `admin/src/components/auth` 目录契约

## 概述

运营管理后台动态 RBAC 权限守卫组件目录。

## 接口契约

- `[PermissionGuard.tsx:PermissionGuard]`: 基于 `useAdminAuthStore.hasPermission` 的 fail-closed 路由级（403 拦截）与按钮级（缺权隐藏）动态权限守卫。
