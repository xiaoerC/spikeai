# `admin/src` 目录契约

## 概述

SpikeAI 运营与治理管理后台（React 19 + Ant Design 5 + Tailwind CSS v4）源码根目录。

## 接口契约

- `[main.tsx]`: 应用挂载入口，首行加载 `@ant-design/v5-patch-for-react-19` 兼容补丁。
- `[App.tsx:default]`: 根组件，装配 `<StyleProvider layer>`、`QueryClientProvider`、`<ConfigProvider>`、`<AntdApp>`、`ErrorBoundary`、绑定 401 单飞刷新并启动会话恢复后挂载 `RouterProvider`。
- `[components/](components/README.md)`: Ant Design Pro 风格动态 RBAC 管理壳层（`AdminShell`）、权限守卫（`PermissionGuard`）与错误边界组件。
- `[features/](features/README.md)`: 登录鉴权与 9 大真联调运营治理业务模块。
- `[router/](router/README.md)`: React Router 7 管理台懒加载路由表与页面级 RBAC 守卫。
- `[services/](services/README.md)`: Axios 强类型客户端、401 单飞刷新、幂等请求头与全量后台 OpenAPI 业务服务。
- `[stores/](stores/README.md)`: 后台独立登录/权限会话 Store 与侧栏折叠/主题状态 Store。
- `[types/](types/README.md)`: `@spikeai/api-types` OpenAPI 契约重导出层。
- `[utils/](utils/README.md)`: 幂等键生成、数字/时间/UUID 格式化与安全剪贴板工具。

## 核心不变量

- 样式入口首行固定声明 `@layer theme, base, antd, components, utilities;` 与 `@import "tailwindcss";`，避免 Tailwind 工具类与 AntD 样式层冲突。
- 全部交互按钮使用 Ant Design `<Button>`，严禁裸 `<button>`、静态 `style={{`、显式 `any`、无净化 `dangerouslySetInnerHTML` 或原生弹窗调用。

## 副作用

- 同步 `html[data-theme]` 主题属性并管理浏览器路由、独立后台本地会话与 `/api/v1` 请求代理。

## 验证方式

- `pnpm --filter @spikeai/admin run typecheck`
- `pnpm --filter @spikeai/admin run check:biome`
- `pnpm --filter @spikeai/admin run lint:ui`
- `pnpm --filter @spikeai/admin run test:unit`
- `pnpm --filter @spikeai/admin run build`
