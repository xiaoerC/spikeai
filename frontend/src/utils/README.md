# `frontend/src/utils` 目录契约

## 概述

C 端前端轻量纯函数工具目录。

## 接口契约

- `[cn.ts:cn]`: 组合 `clsx` 与 `tailwind-merge`，合并条件类名并消除 Tailwind 冲突类。

## 核心不变量

- 工具函数必须保持纯函数无副作用，严禁直接耦合业务 Store 或 DOM 全局状态。

## 副作用

- 无副作用。

## 验证方式

- `pnpm --filter @spikeai/frontend run typecheck`
