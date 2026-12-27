import { create } from 'zustand'
import { stopChatStream } from '@/services/chatWorkbenchApi'
import { extractErrorMessage } from '@/services/http'
import { type SseDoneEvent, type SseErrorEvent, type SseMetaEvent, streamChatReply } from '@/services/sseClient'
import type { ApiSchema } from '@/types/api'

export interface ChatRuntimeState {
  isStreaming: boolean
  activeSessionId: string | null
  activeStreamId: string | null
  pendingUserPrompt: string
  pendingUserMessageId: string | null
  pendingAssistantMessageId: string | null
  streamingText: string
  thinkingText: string
  hitWorldbookIds: string[]
  lastDoneEvent: SseDoneEvent | null
  lastError: string | null
  startStream: (params: {
    sessionId: string
    request: ApiSchema<'ChatStreamRequest'>
    idempotencyKey?: string
    onFinished?: (doneEvent: SseDoneEvent | null) => void | Promise<void>
  }) => Promise<void>
  stopActiveStream: () => Promise<void>
  resetStreamState: () => void
}

let activeController: AbortController | null = null
let pendingDeltaBuffer = ''
let pendingThinkingBuffer = ''
let rafHandle: number | null = null

function scheduleBufferFlush(flushFn: () => void): void {
  if (rafHandle !== null) return
  if (typeof window !== 'undefined' && typeof window.requestAnimationFrame === 'function') {
    rafHandle = window.requestAnimationFrame(() => {
      rafHandle = null
      flushFn()
    })
  } else {
    flushFn()
  }
}

function cancelScheduledFlush(): void {
  if (rafHandle !== null && typeof window !== 'undefined' && typeof window.cancelAnimationFrame === 'function') {
    window.cancelAnimationFrame(rafHandle)
  }
  rafHandle = null
  pendingDeltaBuffer = ''
  pendingThinkingBuffer = ''
}

/**
 * C 端 SSE 流式对话高频瞬态隔离 Store。
 *
 * 架构不变量：
 * - 与 TanStack Query 历史消息缓存物理隔离，仅打字机气泡订阅 `streamingText` / `thinkingText`；
 * - 高频 `delta` 与 `thinking` 分片通过 `requestAnimationFrame` 合并为至多 60fps 批量刷盘；
 * - 发起新流前自动中止同会话遗留 `AbortController`，停止或卸载时双端同步调用 `/stop`。
 */
export const useChatRuntimeStore = create<ChatRuntimeState>((set, get) => {
  const flushBuffersNow = () => {
    if (!pendingDeltaBuffer && !pendingThinkingBuffer) return
    const nextDelta = pendingDeltaBuffer
    const nextThinking = pendingThinkingBuffer
    pendingDeltaBuffer = ''
    pendingThinkingBuffer = ''
    set((state) => ({
      streamingText: nextDelta ? state.streamingText + nextDelta : state.streamingText,
      thinkingText: nextThinking ? state.thinkingText + nextThinking : state.thinkingText,
    }))
  }

  return {
    isStreaming: false,
    activeSessionId: null,
    activeStreamId: null,
    pendingUserPrompt: '',
    pendingUserMessageId: null,
    pendingAssistantMessageId: null,
    streamingText: '',
    thinkingText: '',
    hitWorldbookIds: [],
    lastDoneEvent: null,
    lastError: null,

    startStream: async ({ sessionId, request, idempotencyKey, onFinished }) => {
      if (activeController) {
        await get().stopActiveStream()
      }

      const controller = new AbortController()
      activeController = controller
      cancelScheduledFlush()

      set({
        isStreaming: true,
        activeSessionId: sessionId,
        activeStreamId: null,
        pendingUserPrompt: request.content,
        pendingUserMessageId: null,
        pendingAssistantMessageId: null,
        streamingText: '',
        thinkingText: '',
        hitWorldbookIds: [],
        lastDoneEvent: null,
        lastError: null,
      })

      let donePayload: SseDoneEvent | null = null
      let streamRunId: string | null = null

      try {
        await streamChatReply({
          sessionId,
          request,
          idempotencyKey,
          signal: controller.signal,
          handlers: {
            onMeta: (meta: SseMetaEvent) => {
              if (activeController !== controller) return
              streamRunId = meta.stream_id
              set({
                activeStreamId: meta.stream_id,
                pendingUserMessageId: meta.user_message_id,
                pendingAssistantMessageId: meta.assistant_message_id,
                hitWorldbookIds: meta.hit_worldbook_ids ?? [],
              })
            },
            onThinking: (chunk) => {
              if (activeController !== controller) return
              pendingThinkingBuffer += chunk.delta
              scheduleBufferFlush(flushBuffersNow)
            },
            onDelta: (chunk) => {
              if (activeController !== controller) return
              pendingDeltaBuffer += chunk.delta
              scheduleBufferFlush(flushBuffersNow)
            },
            onDone: (done) => {
              if (activeController !== controller) return
              flushBuffersNow()
              donePayload = done
              set({
                isStreaming: false,
                lastDoneEvent: done,
              })
            },
            onError: (errEvt: SseErrorEvent) => {
              if (activeController !== controller) return
              flushBuffersNow()
              const suffix = errEvt.refunded ? '（已自动全额退回预冻结额度）' : ''
              set({
                isStreaming: false,
                lastError: `${errEvt.message}${suffix}`,
              })
            },
          },
        })
      } catch (err) {
        if (!controller.signal.aborted && activeController === controller) {
          flushBuffersNow()
          set({
            isStreaming: false,
            lastError: extractErrorMessage(err, '流式生成中断，请稍后重试'),
          })
        }
      } finally {
        if (activeController === controller) {
          flushBuffersNow()
          activeController = null
          set({ isStreaming: false })
          if (donePayload || streamRunId) {
            await onFinished?.(donePayload)
          }
        }
      }
    },

    stopActiveStream: async () => {
      const streamId = get().activeStreamId
      const controller = activeController
      activeController = null
      cancelScheduledFlush()
      if (controller && !controller.signal.aborted) {
        controller.abort()
      }
      set({ isStreaming: false })
      if (streamId) {
        try {
          await stopChatStream(streamId)
        } catch {
          // 流已先于中止信号结束时忽略服务端幂等关闭异常
        }
      }
    },

    resetStreamState: () => {
      const controller = activeController
      activeController = null
      cancelScheduledFlush()
      if (controller && !controller.signal.aborted) {
        controller.abort()
      }
      set({
        isStreaming: false,
        activeSessionId: null,
        activeStreamId: null,
        pendingUserPrompt: '',
        pendingUserMessageId: null,
        pendingAssistantMessageId: null,
        streamingText: '',
        thinkingText: '',
        hitWorldbookIds: [],
        lastDoneEvent: null,
        lastError: null,
      })
    },
  }
})
