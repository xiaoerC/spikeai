# `admin/src/views/dashboard` 目录契约

## 概述

管理后台系统总览视图目录，提供实时后端存活与就绪探针观测面板。

## 接口契约

- `[DashboardPage.tsx:DashboardPage]`: 实时调用 `/api/v1/health` 与 `/api/v1/ready` 展示底座连通状态与响应明细，零硬编码假指标。

## 核心不变量

- 探针异常时显式展示错误信息与手动重探按钮，严禁静默降级为虚假健康态。
- 全部交互按钮使用 Ant Design `<Button>`，消息反馈使用 `AntdApp.useApp().message`。

## 副作用

- 通过 TanStack Query 发起 `/api/v1/health` 与 `/api/v1/ready` 请求。

## 验证方式

- `pnpm --filter @spikeai/admin run typecheck`
- `pnpm --filter @spikeai/admin run check:biome`
