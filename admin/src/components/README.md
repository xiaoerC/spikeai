# `admin/src/components` 目录契约

## 概述

管理后台公共基础组件目录，划分异常反馈与管理壳层两个子域。

## 接口契约

- `[auth/](auth/README.md)`: 动态 RBAC fail-closed 路由与按钮级权限守卫（`PermissionGuard`）。
- `[feedback/](feedback/README.md)`: React 运行时错误边界、路由降级与懒加载占位组件。
- `[layout/](layout/README.md)`: Ant Design Pro 风格运营管理台主壳层（`AdminShell`）。

## 核心不变量

- 全部交互按钮必须使用 Ant Design `<Button>`，严禁裸写 `<button>` 或静态 `style={{`。

## 副作用

- 仅限路由切换与主题状态读取。

## 验证方式

- `pnpm --filter @spikeai/admin run lint:ui`
- `pnpm --filter @spikeai/admin run typecheck`
