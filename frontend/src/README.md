# `frontend/src` 目录契约

## 概述

叙梦 Naro（SpikeAI C 端）React 19 + Tailwind CSS v4 沉浸式暗夜暖金前端源码根目录。

## 接口契约

- `[main.tsx]`: 应用挂载入口，注入全局样式并渲染根组件。
- `[App.tsx:default]`: 根组件，装配 `QueryClientProvider`、`ErrorBoundary`、`RouterProvider`、认证拦截恢复、全局 `<AuthModal />` 与 Sonner 暗黑通知容器。
- `[components/](components/README.md)`: 暗夜暖金基础交互原语、安全 HTML 渲染、错误边界与四断点主壳层组件。
- `[features/](features/README.md)`: 按业务领域内聚的认证、角色市场、角色详情、创作工坊、历史会话、个人钱包与对话入口模块。
- `[router/](router/README.md)`: React Router 7 按特性懒加载应用路由装配。
- `[services/](services/README.md)`: Axios 强类型 HTTP 客户端、全量 OpenAPI 业务接口封装、TanStack Query 实例与缓存键工厂。
- `[stores/](stores/README.md)`: Zustand v5 布局、专注态、Inspector 与认证会话状态管理。
- `[types/](types/README.md)`: `@spikeai/api-types` OpenAPI 强类型契约重导出层。
- `[utils/](utils/README.md)`: 类名合并、UUID 幂等键生成、DOMPurify 富文本净化与指标/时间格式化工具。

## 核心不变量

- 样式入口固定以 `@layer theme, base, components, utilities;` 与 `@import "tailwindcss";` 起首，使用暗夜暖金 `--naro-*` 语义变量。
- 全量源码严禁出现裸 `<button>`（`Button.tsx` 原语除外）、静态 `style={{`、显式 `any`、硬锁窄屏容器、原生弹窗调用或未净化 HTML 注入。
