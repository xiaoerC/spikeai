# `admin/src/types` 目录契约

## 概述

管理后台共享类型与 OpenAPI 强类型契约重导出层。

## 接口契约

- `[api.ts:ApiSchema]`: 重导出 `@spikeai/api-types` 中的 `paths`、`components`、`operations`、`ApiSchema` 与 `[api.ts:ApiResponseEnvelope]`。

## 核心不变量

- 严禁在管理台手工重复声明后端接口模型，统一经 `@/types/api` 消费共享包契约。

## 副作用

- 纯类型声明，无运行时副作用。

## 验证方式

- `pnpm --filter @spikeai/admin run typecheck`
