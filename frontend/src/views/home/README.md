# `frontend/src/views/home` 目录契约

## 概述

叙梦 Naro C 端初始主视图目录，展示暗夜暖金四断点布局能力与后端存活/就绪实时连通状态。

## 接口契约

- `[HomePage.tsx:HomePage]`: 实时轮询 `/api/v1/health` 与 `/api/v1/ready` 后端探针，提供沉浸专注切换、侧栏折叠演示与 `AdaptiveSheet` 上下文检视抽屉交互。

## 核心不变量

- 零假数据、零硬编码伪造卡片指标；后端离线时显式展示实时错误与手动重探按钮。
- 严格遵循四断点自适应流体布局，所有交互按钮使用 `[../../components/primitives/Button.tsx:Button]` 原语。

## 副作用

- 通过 TanStack Query 调用 `/api/v1/health` 与 `/api/v1/ready`，并通过 Sonner Toast 反馈用户操作。

## 验证方式

- `pnpm --filter @spikeai/frontend run typecheck`
- `pnpm --filter @spikeai/frontend run test:e2e:smoke`
