# `frontend/src/utils` 目录契约

## 概述

C 端前端无副作用纯工具函数目录，提供类名合并、幂等键生成、HTML 安全净化与指标/时间格式化。

## 接口契约

- `[cn.ts:cn]`: 结合 `clsx` 与 `tailwind-merge` 的样式类名安全合并工具。
- `[idempotency.ts:createIdempotencyKey]`: 生成带前缀的 UUIDv4 幂等键，供签到、打赏、推流等写操作携带 `Idempotency-Key`。
- `[sanitize.ts:sanitizeRichHtml]`: 基于严格白名单 `DOMPurify` 的轻量富文本净化与 Fragment 构建工具（`[sanitize.ts:sanitizeRichHtmlToFragment]`），同时提供 `[sanitize.ts:formatCompactNumber]`、`[sanitize.ts:formatRelativeTime]` 与 `[sanitize.ts:formatDateTime]`。

## 核心不变量

- 所有函数保持确定性纯计算，无全局状态修改或网络 I/O。
- `sanitizeRichHtml` 严格禁止 `<script>`、`<iframe>`、`style` 与内联事件处理器。
