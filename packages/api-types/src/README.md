# `packages/api-types/src` 目录契约

## 概述

SpikeAI 前后端共享的 OpenAPI TypeScript 强类型契约源码目录，供 `@spikeai/frontend` 与 `@spikeai/admin` 共同消费。

## 接口契约

- `[index.ts:ApiSchema]`: 重导出后端 OpenAPI 生成的 `paths`、`components`、`operations` 类型，并提供 `ApiSchema<K>` 与 `[index.ts:ApiResponseEnvelope]` 统一响应包络泛型。

## 核心不变量

- `*.d.ts`（如 `openapi.d.ts`）由后端 OpenAPI 导出脚本自动覆盖维护，禁止手工新增业务领域接口声明，目录契约跳过 `*.d.ts` 登记。
- 所有前端服务层必须经 `@spikeai/api-types` 消费后端契约，保持前后端类型单真源。

## 副作用

- 纯类型声明，无运行时副作用。

## 验证方式

- `pnpm --filter @spikeai/api-types run typecheck`
- `pnpm run check:api-types`
