# `frontend/src/features/chat-workbench/stream` 目录契约

## 概述

C 端对话工作台聊天流核心特性目录，负责虚拟滚动阅读画布、记忆化消息块渲染注册表、SSE 高频流式打字机气泡、自适应对话输入控制栏以及 TTS 语音朗读与环境音 BGM 控制条。

## 接口契约

- `[ChatStreamCanvas.tsx:ChatStreamCanvas]`: 基于 `@tanstack/react-virtual` 的动态测量虚拟滚动阅读画布（居中 `max-w-[855px]`），维护底部自动跟随、手动上翻暂停与「回到底部」浮钮，并在底部承接流式气泡。
- `[MessageBlockRegistry.tsx:MessageBlockRegistry]`: `React.memo` 记忆化单条消息渲染组件，统一渲染沙箱状态卡片、代码块、轻量富文本与纯正文，内置可折叠 `[MessageBlockRegistry.tsx:ThinkingBlock]`、上下文追踪 `[MessageBlockRegistry.tsx:ContextTraceChip]` 及朗读/分叉/回溯/复制/删除快捷操作条。
- `[messageBlockParser.ts:parseMessageBlocks]`: 纯函数消息分段解析器，提取 `html-card` 围栏、平衡标签 `<div class="mvu-card">` 状态卡片、代码块与轻量富文本，并导出追踪 ID 读取工具 `[messageBlockParser.ts:readTraceIdList]`。
- `[StreamingBubble.tsx:StreamingBubble]`: 高频瞬态流式打字机气泡，作为唯一订阅 `streamingText` 与 `thinkingText` 的前端组件，展示实时思考链、命中世界书徽标、「停止生成」控制以及失败退款提示与重发入口。
- `[ChatComposerBar.tsx:ChatComposerBar]`: 底部自适应多行输入控制栏，支持 `Enter` 发送与 `Shift+Enter` 换行、中文 IME 组合态防误发送、流式态自动切换暗红「停止生成」按钮，以及模型选择胶囊与单轮费用展示。
- `[MediaAudioBar.tsx:MediaAudioBar]`: TTS 语音合成播放与环境音 BGM 偏好控制条，调用 `[../../../services/chatWorkbenchApi.ts:synthesizeTTSAudio]` 并严格管理 `Audio` 实例与 `ObjectURL` 释放生命周期。

## 核心不变量

- 高频瞬态隔离：仅 `[StreamingBubble.tsx:StreamingBubble]` 订阅 `[../../../stores/chatRuntimeStore.ts:useChatRuntimeStore]` 的 `streamingText` 与 `thinkingText`，消息列表与输入栏严禁订阅这两个字段。
- 内容安全沙箱：自定义 `html-card` 代码围栏与 `<div class="mvu-card">` 状态面板统一隔离送入 `[../../../components/primitives/SandboxFrame.tsx:SandboxFrame]`（零 `allow-same-origin`），轻量富文本统一送入 `[../../../components/primitives/SafeHtml.tsx:SafeHtml]`。
- UI 规范红线：所有交互按钮统一使用 `[../../../components/primitives/Button.tsx:Button]`，零裸 `<button>`、零静态 `style={{`、零原生 `alert`/`confirm`/`prompt`，虚拟滚动偏移通过 `useLayoutEffect` 与 DOM `ref` 更新。
- 音频资源零泄漏：`[MediaAudioBar.tsx:MediaAudioBar]` 在文本切换、主动停止、播放结束或组件卸载时必须中止在途请求、执行 `pause()` 并调用 `URL.revokeObjectURL`。

## 验证方式

- `pnpm --filter @spikeai/frontend exec vitest run src/features/chat-workbench/stream/ChatStreamCanvas.test.tsx`
- `pnpm --filter @spikeai/frontend run lint:ui`
- `pnpm --filter @spikeai/frontend run typecheck`
