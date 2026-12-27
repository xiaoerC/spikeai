# `admin/src/components/layout` 目录契约

## 概述

SpikeAI 运营管理后台动态 RBAC 主壳层组件目录。

## 接口契约

- `[AdminShell.tsx:AdminShell]`: 校验后台独立登录态、按服务端权限码动态裁剪 9 大运营菜单的左侧可折叠导航栏、顶部工具栏（部门标记、明暗主题切换、管理员自主改密与安全登出）及流体工作区容器。

## 核心不变量

- 全量导航与操作按钮均采用 Ant Design `<Button>`，禁止裸写 `<button>` 或静态内联 `style={{`。
- 未登录状态自动重定向至 `/login` 并携带回跳地址；左侧菜单严格 fail-closed 过滤，仅呈现当前管理员已获授权的运营治理域。

## 副作用

- 读写 `[../../stores/adminAuthStore.ts:useAdminAuthStore]` 与 `[../../stores/uiStore.ts:useUiStore]` 状态，触发 React Router 导航与登出接口吊销。

## 验证方式

- `pnpm --filter @spikeai/admin run lint:ui`
- `pnpm --filter @spikeai/admin run typecheck`
