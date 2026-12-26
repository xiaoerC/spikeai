# `frontend/src/components/feedback` 目录契约

## 概述

C 端前端全局异常边界、路由降级与动态分包加载占位组件目录。

## 接口契约

- `[ErrorBoundary.tsx:ErrorBoundary]`: React 运行时渲染异常边界，防止未捕获错误导致整页白屏。
- `[ErrorBoundary.tsx:RouteErrorFallback]`: React Router 路由级异常与分包过期降级视图。
- `[ErrorBoundary.tsx:RouteSuspenseFallback]`: 路由懒加载统一暗夜加载占位视图。

## 核心不变量

- 异常恢复操作全部使用 `[../primitives/Button.tsx:Button]` 原语，禁止原生弹窗与裸按钮。

## 副作用

- 捕获渲染异常并输出 `console.error`，用户手动触发刷新或回首页时执行导航跳转。

## 验证方式

- `pnpm --filter @spikeai/frontend run typecheck`
- `pnpm --filter @spikeai/frontend run lint:ui`
