# `frontend/src/views` 目录契约

## 概述

C 端前端按业务域组织的页面视图目录。

## 接口契约

- `[home/](home/README.md)`: 暗夜暖金主入口与四断点自适应运行时状态页。

## 核心不变量

- 视图层消费 `@/services/*` 与 `@/types/api` 的真实后端数据，严禁编写伪造业务统计与静默假成功逻辑。

## 副作用

- 通过 TanStack Query 发起后端只读或变更请求，交互反馈统一经 Sonner Toast 或 `AdaptiveSheet` 呈现。

## 验证方式

- `pnpm --filter @spikeai/frontend run typecheck`
- `pnpm --filter @spikeai/frontend run lint:ui`
