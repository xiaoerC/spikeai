import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useChatRuntimeStore } from './chatRuntimeStore'

const stopChatStreamMock = vi.fn().mockResolvedValue({
  stream_id: 'run_test',
  aborted: true,
  signal_channel: 'chat:abort:run_test',
})

vi.mock('@/services/chatWorkbenchApi', () => ({
  stopChatStream: (...args: unknown[]) => stopChatStreamMock(...args),
}))

function createMockSseResponse(chunks: string[]): Response {
  const encoder = new TextEncoder()
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk))
      }
      controller.close()
    },
  })
  return new Response(stream, {
    status: 200,
    headers: { 'Content-Type': 'text/event-stream; charset=utf-8' },
  })
}

describe('chatRuntimeStore & sseClient', () => {
  const originalFetch = globalThis.fetch

  beforeEach(() => {
    vi.clearAllMocks()
    useChatRuntimeStore.getState().resetStreamState()
  })

  afterEach(() => {
    globalThis.fetch = originalFetch
    useChatRuntimeStore.getState().resetStreamState()
  })

  it('parses meta, thinking, delta, heartbeat, and done events cleanly', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        createMockSseResponse([
          'event: meta\ndata: {"stream_id":"run_1","session_id":"s1","user_message_id":"u1","assistant_message_id":"a1","hit_worldbook_ids":["wb_1"]}\n\n',
          'event: thinking\ndata: {"delta":"推演中"}\n\n',
          'event: delta\ndata: {"delta":"夜雨","seq":1}\n\n',
          'event: heartbeat\ndata: {"ts":1760000000}\n\n',
          'event: delta\ndata: {"delta":"落灯塔。","seq":2}\n\n',
          'event: done\ndata: {"assistant_message_id":"a1","finish_reason":"stop","usage":{"prompt_tokens":10,"completion_tokens":8}}\n\n',
        ]),
      )
    globalThis.fetch = fetchMock as unknown as typeof fetch

    const onFinished = vi.fn()
    await useChatRuntimeStore.getState().startStream({
      sessionId: 's1',
      request: { content: '你好' },
      idempotencyKey: 'chat-idem-test',
      onFinished,
    })

    const state = useChatRuntimeStore.getState()
    expect(state.isStreaming).toBe(false)
    expect(state.activeStreamId).toBe('run_1')
    expect(state.hitWorldbookIds).toEqual(['wb_1'])
    expect(state.thinkingText).toBe('推演中')
    expect(state.streamingText).toBe('夜雨落灯塔。')
    expect(state.lastDoneEvent?.finish_reason).toBe('stop')
    expect(onFinished).toHaveBeenCalledTimes(1)

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    const reqHeaders = init.headers as Record<string, string>
    expect(reqHeaders['Idempotency-Key']).toBe('chat-idem-test')
  })

  it('handles SSE error event with refunded message', async () => {
    globalThis.fetch = vi
      .fn()
      .mockResolvedValue(
        createMockSseResponse([
          'event: error\ndata: {"code":"UPSTREAM_UNAVAILABLE","message":"上游渠道超时","refunded":true}\n\n',
        ]),
      ) as unknown as typeof fetch

    await useChatRuntimeStore.getState().startStream({
      sessionId: 's1',
      request: { content: '测试异常' },
    })

    const state = useChatRuntimeStore.getState()
    expect(state.isStreaming).toBe(false)
    expect(state.lastError).toContain('上游渠道超时')
    expect(state.lastError).toContain('全额退回')
  })

  it('aborts active stream and notifies backend stop endpoint', async () => {
    useChatRuntimeStore.setState({
      isStreaming: true,
      activeStreamId: 'run_abort_1',
    })
    await useChatRuntimeStore.getState().stopActiveStream()
    expect(useChatRuntimeStore.getState().isStreaming).toBe(false)
    expect(stopChatStreamMock).toHaveBeenCalledWith('run_abort_1')
  })
})
