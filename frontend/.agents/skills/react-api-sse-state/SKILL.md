---
name: react-api-sse-state
description: SpikeAI v2 C 端契约、状态与安全流式消费规范：@spikeai/api-types 单真源、TanStack Query v5、Zustand v5 流式瞬态隔离、eventsource-parser + AbortController SSE 以及 DOMPurify + CSP Iframe 安全沙箱。仅在处理 frontend/ 目录代码时生效。
---

# C 端 API 契约、SSE 与安全状态管理规范

本规范仅适用于 `frontend/` 代码。

---

## 一、 `@spikeai/api-types` 单真源契约

1. 所有请求与响应 DTO 类型必须唯一从 `@spikeai/api-types` 导入或派生，严禁在 `frontend/src/` 内手写平行接口副本。
2. 严禁在生产代码中引入显式 `any`（受 Biome 与 `scripts/gates.py hygiene` 棘轮守卫）；未知载荷使用 `unknown` 配合类型守卫收窄。
3. HTTP 客户端统一解包标准 `ApiResponse[T]` 信封并携带 C 端 `Authorization: Bearer <token>` 与 `Idempotency-Key`（发消息、支付等写操作必传 UUID）；收到 `401 UNAUTHORIZED` 时立即清空本地登录态并跳转登录页。

---

## 二、 服务端实态 vs 流式高频瞬态分层

1. **TanStack Query v5（服务端实态）**：
   * 角色广场、角色详情、会话列表、历史消息树、世界书与钱包余额统一由 TanStack Query 管理，使用集中式 `queryKeys` 工厂；
   * 变更请求使用 `useMutation`；若启用乐观更新，`onError` 必须回滚前置快照并经 Toast 明确报错；后端失败时严禁生成本地假 ID 或假余额继续流程。
2. **Zustand v5（UI 与 SSE 高频瞬态）**：
   * 正在流式生成的打字机增量文本（`streamingText`）、思考链缓冲（`thinkingText`）、当前激活 `streamId` 及 Inspector 展开态存放在独立 Zustand Store；
   * 订阅方必须使用精确 Selector（仅打字机气泡订阅 `streamingText`），严禁让消息历史列表或 DAG 画布随每个 Token 重渲染；
   * 高频增量更新合并至 `requestAnimationFrame`（60fps）批量刷入视图，流结束后将最终消息落回 TanStack Query 缓存并清空瞬态缓冲。

---

## 三、 SSE 消费规范（`fetch` + `eventsource-parser` + `AbortController`）

1. **禁用原生 `EventSource`**：原生 `EventSource` 无法携带 `Authorization` 与 `Idempotency-Key` 请求头且不支持 `POST` 请求体；统一使用 `fetch` + `ReadableStream` + `eventsource-parser` + `AbortController`。
2. **严格生命周期取消与防竞态**：
   * 每次发起新流前，必须先中止上一条同会话未结束流的 `AbortController`；
   * 组件卸载、切换会话/分支或用户点击「停止生成」时，立即执行 `controller.abort()` 并异步调用后端中止接口释放上游连接；
   * 仅解析契约定义的 6 类事件：`meta`、`thinking`、`delta`、`heartbeat`、`done`、`error`，忽略已过期 `streamId` 的任何回调。

---

## 四、 DOMPurify 与 CSP Iframe 安全沙箱

1. **轻量富文本净化**：任何传入 `dangerouslySetInnerHTML` 的角色设定或对话富文本，必须先经集中封装的严格白名单 `DOMPurify.sanitize(html)` 净化（禁止 `<script>`、`<iframe>`、内联事件与 `javascript:` 协议）。
2. **自定义状态面板强隔离 (`<SandboxFrame />`)**：
   * 角色卡复杂 HTML/CSS 状态栏一律隔离渲染在独立 `<iframe sandbox="allow-scripts">` 中，**绝对禁止同时配置 `allow-same-origin`**；
   * 沙箱文档注入严格 `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline';">`，阻断网络外联与表单提交；
   * `window.addEventListener("message", ...)` 必须校验 `event.source === iframeRef.current?.contentWindow` 与严格消息结构白名单（仅接收高度同步等只读受控指令）。
3. **凭据零泄漏**：Token 明文严禁打入 `console.log` 或拼接进 URL Query。
