# `admin/src/utils` 目录契约

## 概述

管理后台纯工具函数目录，提供写操作幂等键生成、数字/时间格式化、UUID 缩写与剪贴板辅助。

## 接口契约

- `[idempotency.ts:createIdempotencyKey]`: 生成带前缀的 UUIDv4 `Idempotency-Key` 幂等键。
- `[format.ts:formatDateTime]`: 提供 `[format.ts:formatInteger]`、`[format.ts:formatDateTime]`、`[format.ts:shortUuid]` 与 `[format.ts:copyTextToClipboard]`。
