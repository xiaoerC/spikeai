# `frontend/src` 目录契约

## 概述

叙梦 Naro（SpikeAI C 端）React 19 + Tailwind CSS v4 沉浸式暗夜暖金前端源码根目录。

## 接口契约

- `[main.tsx]`: 应用挂载入口，注入全局样式并渲染根组件。
- `[App.tsx:default]`: 根组件，装配 `QueryClientProvider`、`ErrorBoundary`、`RouterProvider` 与 Sonner 暗黑通知容器。
- `[components/](components/README.md)`: 按钮/自适应抽屉原语、错误边界与四断点主壳层组件。
- `[router/](router/README.md)`: React Router 7 应用路由装配。
- `[services/](services/README.md)`: Axios 强类型 HTTP 客户端、TanStack Query 实例与缓存键工厂。
- `[stores/](stores/README.md)`: Zustand v5 布局、专注态与右侧 Inspector 状态管理。
- `[types/](types/README.md)`: `@spikeai/api-types` OpenAPI 强类型契约重导出层。
- `[utils/](utils/README.md)`: Tailwind CSS 类名安全合并工具。
- `[views/](views/README.md)`: 业务视图入口目录。

## 核心不变量

- 样式入口固定以 `@layer theme, base, components, utilities;` 与 `@import "tailwindcss";` 起首，使用暗夜暖金 `--naro-*` 语义变量。
- 全量源码严禁出现裸 `<button>`（`Button.tsx` 原语除外）、静态 `style={{`、显式 `any`、硬锁窄屏容器或原生弹窗调用。

## 副作用

- 应用挂载时绑定浏览器 DOM 根节点，网络请求均受 `AbortController` 生命周期控制。

## 验证方式

- `pnpm --filter @spikeai/frontend run typecheck`
- `pnpm --filter @spikeai/frontend run check:biome`
- `pnpm --filter @spikeai/frontend run lint:ui`
- `pnpm --filter @spikeai/frontend run test:unit`
