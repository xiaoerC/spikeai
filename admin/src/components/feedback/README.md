# `admin/src/components/feedback` 目录契约

## 概述

管理后台运行时渲染错误边界、路由级降级与懒加载占位组件目录。

## 接口契约

- `[ErrorBoundary.tsx:ErrorBoundary]`: React 类组件异常边界，防止渲染异常导致管理台白屏。
- `[ErrorBoundary.tsx:RouteErrorFallback]`: React Router 路由异常与动态分包过期降级视图。
- `[ErrorBoundary.tsx:RouteSuspenseFallback]`: 路由懒加载统一居中加载占位组件。

## 核心不变量

- 所有异常恢复操作均基于 Ant Design `<Button>` 与 `<Result>`，禁止原生弹窗。

## 副作用

- 记录错误日志至控制台，并在用户手动点击恢复按钮时刷新或跳转首页。

## 验证方式

- `pnpm --filter @spikeai/admin run typecheck`
- `pnpm --filter @spikeai/admin run lint:ui`
