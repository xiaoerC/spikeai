# `frontend/src/utils` 目录契约

## 概述

C 端前端无副作用纯工具函数与本地缓存辅助目录，提供类名合并、幂等键生成、HTML 安全净化、指标格式化与对话增量快照缓存。

## 接口契约

- `[cn.ts:cn]`: 结合 `clsx` 与 `tailwind-merge` 的样式类名安全合并工具。
- `[idempotency.ts:createIdempotencyKey]`: 生成带前缀的 UUIDv4 幂等键，供签到、打赏、推流等写操作携带 `Idempotency-Key`。
- `[sanitize.ts:sanitizeRichHtml]`: 基于严格白名单 `DOMPurify` 的轻量富文本净化与 Fragment 构建工具（`[sanitize.ts:sanitizeRichHtmlToFragment]`），同时提供 `[sanitize.ts:formatCompactNumber]`、`[sanitize.ts:formatRelativeTime]` 与 `[sanitize.ts:formatDateTime]`。
- `[chatSnapshotCache.ts:saveSessionMessagesSnapshot]`: 基于 `idb-keyval` 的会话消息增量快照持久化与恢复工具（`[chatSnapshotCache.ts:loadSessionMessagesSnapshot]`、`[chatSnapshotCache.ts:clearSessionSnapshot]`）。

## 核心不变量

- `sanitizeRichHtml` 严格禁止 `<script>`、`<iframe>`、`style` 与内联事件处理器。
- `chatSnapshotCache` 仅作只读加速快照，服务端真实数据回传后立即覆盖；存储受限时安全降级。
