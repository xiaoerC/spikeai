# `admin/src/views` 目录契约

## 概述

管理后台业务视图根目录。

## 接口契约

- `[dashboard/](dashboard/README.md)`: 后端存活与就绪实时探针总览页。

## 核心不变量

- 严禁编写硬编码模拟 KPI 或伪造列表数据；所有运行态指标必须源自真实后端接口响应。

## 副作用

- 通过 TanStack Query 消费 `/api/v1/*` 后端管理接口。

## 验证方式

- `pnpm --filter @spikeai/admin run typecheck`
- `pnpm --filter @spikeai/admin run lint:ui`
