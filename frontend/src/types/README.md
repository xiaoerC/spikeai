# `frontend/src/types` 目录契约

## 概述

C 端前端共享类型与 OpenAPI 强类型契约重导出层。

## 接口契约

- `[api.ts:ApiSchema]`: 重导出 `@spikeai/api-types` 中的 `paths`、`components`、`operations`、`ApiSchema` 与 `[api.ts:ApiResponseEnvelope]`。

## 核心不变量

- 禁止在前端手工重复声明后端接口 DTO，统一经 `@/types/api` 消费共享包契约。

## 副作用

- 纯类型声明，无运行时副作用。

## 验证方式

- `pnpm --filter @spikeai/frontend run typecheck`
