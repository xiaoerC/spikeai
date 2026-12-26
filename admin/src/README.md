# `admin/src` 目录契约

## 概述

SpikeAI 运营与治理管理后台（React 19 + Ant Design 5 + Tailwind CSS v4）源码根目录。

## 接口契约

- `[main.tsx]`: 应用挂载入口，首行加载 `@ant-design/v5-patch-for-react-19` 兼容补丁。
- `[App.tsx:default]`: 根组件，装配 `<StyleProvider layer>`、`QueryClientProvider`、`<ConfigProvider>`、`<AntdApp>`、`ErrorBoundary` 与 `RouterProvider`。
- `[components/](components/README.md)`: Ant Design Pro 风格管理壳层（`AdminShell`）与错误边界组件。
- `[router/](router/README.md)`: React Router 7 管理台路由表。
- `[services/](services/README.md)`: Axios 强类型客户端、TanStack Query 单例与缓存键工厂。
- `[stores/](stores/README.md)`: 管理台侧栏折叠与主题状态 Store。
- `[types/](types/README.md)`: `@spikeai/api-types` OpenAPI 契约重导出层。
- `[views/](views/README.md)`: 运营管理页面视图目录。

## 核心不变量

- 样式入口首行固定声明 `@layer theme, base, antd, components, utilities;` 与 `@import "tailwindcss";`，避免 Tailwind 工具类与 AntD 样式层冲突。
- 全部交互按钮使用 Ant Design `<Button>`，严禁裸 `<button>`、静态 `style={{`、显式 `any` 或原生弹窗调用。

## 副作用

- 同步 `html[data-theme]` 主题属性并管理浏览器路由与 `/api/v1` 请求代理。

## 验证方式

- `pnpm --filter @spikeai/admin run typecheck`
- `pnpm --filter @spikeai/admin run check:biome`
- `pnpm --filter @spikeai/admin run lint:ui`
- `pnpm --filter @spikeai/admin run test:unit`
