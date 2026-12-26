# `frontend/src/components` 目录契约

## 概述

C 端前端可复用基础组件目录，按原语、反馈与布局壳层三层内聚组织。

## 接口契约

- `[primitives/](primitives/README.md)`: 全局按钮原语（`Button`）与桌面/移动自适应浮层原语（`AdaptiveSheet`）。
- `[feedback/](feedback/README.md)`: 运行时与路由级错误边界及懒加载占位组件。
- `[layout/](layout/README.md)`: 四断点自适应暗夜暖金主壳层（`AppShell`）。

## 核心不变量

- 全站按钮统一使用 `[primitives/Button.tsx:Button]`，严禁在业务组件中编写裸 `<button>`。
- 禁止编写静态内联 `style={{` 与硬锁窄屏容器类名。

## 副作用

- 仅限组件内部媒体查询订阅与路由导航触发。

## 验证方式

- `pnpm --filter @spikeai/frontend run lint:ui`
- `pnpm --filter @spikeai/frontend run typecheck`
