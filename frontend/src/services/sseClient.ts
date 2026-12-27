import { createParser, type EventSourceMessage } from 'eventsource-parser'
import { stopChatStream } from '@/services/chatWorkbenchApi'
import { ApiBusinessError, getAccessToken } from '@/services/http'
import type { ApiSchema } from '@/types/api'
import { createIdempotencyKey } from '@/utils/idempotency'

export interface SseMetaEvent {
  stream_id: string
  session_id: string
  branch_id?: string
  user_message_id: string
  assistant_message_id: string
  parent_id?: string | null
  hit_worldbook_ids: string[]
  model_id?: string
}

export interface SseThinkingEvent {
  delta: string
}

export interface SseDeltaEvent {
  delta: string
  seq: number
}

export interface SseHeartbeatEvent {
  ts: number
}

export interface SseDoneEvent {
  assistant_message_id: string
  finish_reason: string
  usage?: {
    prompt_tokens: number
    completion_tokens: number
  }
  billing?: {
    charged_star_coins?: number
    charged_moon_essence?: number
    refunded_star_coins?: number
    refunded_moon_essence?: number
    balance_star_coins?: number
    balance_moon_essence?: number
  }
}

export interface SseErrorEvent {
  code: string
  message: string
  refunded?: boolean
  request_id?: string
}

export interface StreamChatHandlers {
  onMeta?: (payload: SseMetaEvent) => void
  onThinking?: (payload: SseThinkingEvent) => void
  onDelta?: (payload: SseDeltaEvent) => void
  onHeartbeat?: (payload: SseHeartbeatEvent) => void
  onDone?: (payload: SseDoneEvent) => void
  onError?: (payload: SseErrorEvent) => void
}

export interface StreamChatOptions {
  sessionId: string
  request: ApiSchema<'ChatStreamRequest'>
  idempotencyKey?: string
  signal: AbortSignal
  handlers: StreamChatHandlers
}

function safeParseJson(raw: string): Record<string, unknown> | null {
  try {
    const parsed: unknown = JSON.parse(raw)
    return typeof parsed === 'object' && parsed !== null ? (parsed as Record<string, unknown>) : null
  } catch {
    return null
  }
}

/**
 * 基于 `fetch` + `ReadableStream` + `eventsource-parser` + `AbortController` 的 C 端结构化 SSE 客户端。
 * 禁用原生 `EventSource`，完整支持 `Authorization`、`Idempotency-Key` 与 6 类业务事件分发。
 */
export async function streamChatReply({
  sessionId,
  request,
  idempotencyKey,
  signal,
  handlers,
}: StreamChatOptions): Promise<void> {
  const token = getAccessToken()
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Accept: 'text/event-stream',
    'X-SpikeAI-Requested-With': 'fetch',
    'Idempotency-Key': idempotencyKey ?? createIdempotencyKey('chat'),
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`
  }

  const response = await fetch(`/api/v1/chat/sessions/${sessionId}/stream`, {
    method: 'POST',
    headers,
    body: JSON.stringify(request),
    credentials: 'include',
    signal,
  })

  if (!response.ok) {
    const rawText = await response.text()
    const parsed = safeParseJson(rawText)
    const errMessage =
      (typeof parsed?.message === 'string' && parsed.message) ||
      (typeof parsed?.detail === 'string' && parsed.detail) ||
      `流式对话请求失败 (HTTP ${response.status})`
    const errCode = typeof parsed?.code === 'number' ? parsed.code : response.status
    const requestId = typeof parsed?.request_id === 'string' ? parsed.request_id : null
    throw new ApiBusinessError(errCode, errMessage, requestId, response.status)
  }

  if (!response.body) {
    throw new Error('后端响应缺少可读流，无法建立 SSE 连接')
  }

  let currentStreamId: string | null = null

  const dispatchEvent = (msg: EventSourceMessage) => {
    const eventName = msg.event || 'message'
    const payload = safeParseJson(msg.data)
    if (!payload) return

    if (eventName === 'meta') {
      const meta = payload as unknown as SseMetaEvent
      currentStreamId = meta.stream_id || currentStreamId
      handlers.onMeta?.(meta)
      return
    }
    if (eventName === 'thinking') {
      handlers.onThinking?.(payload as unknown as SseThinkingEvent)
      return
    }
    if (eventName === 'delta') {
      handlers.onDelta?.(payload as unknown as SseDeltaEvent)
      return
    }
    if (eventName === 'heartbeat') {
      handlers.onHeartbeat?.(payload as unknown as SseHeartbeatEvent)
      return
    }
    if (eventName === 'done') {
      handlers.onDone?.(payload as unknown as SseDoneEvent)
      return
    }
    if (eventName === 'error') {
      handlers.onError?.(payload as unknown as SseErrorEvent)
    }
  }

  const parser = createParser({ onEvent: dispatchEvent })
  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')

  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) {
        parser.feed(decoder.decode())
        break
      }
      parser.feed(decoder.decode(value, { stream: true }))
    }
  } catch (err) {
    if (signal.aborted && currentStreamId) {
      void stopChatStream(currentStreamId).catch(() => undefined)
      return
    }
    throw err
  } finally {
    reader.releaseLock()
  }
}
