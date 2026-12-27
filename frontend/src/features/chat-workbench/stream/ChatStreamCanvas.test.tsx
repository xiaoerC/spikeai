import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ChatComposerBar } from '@/features/chat-workbench/stream/ChatComposerBar'
import { ChatStreamCanvas } from '@/features/chat-workbench/stream/ChatStreamCanvas'
import { MediaAudioBar } from '@/features/chat-workbench/stream/MediaAudioBar'
import { StreamingBubble } from '@/features/chat-workbench/stream/StreamingBubble'
import { synthesizeTTSAudio } from '@/services/chatWorkbenchApi'
import { useChatRuntimeStore } from '@/stores/chatRuntimeStore'
import type { ApiSchema } from '@/types/api'

vi.mock('@/services/chatWorkbenchApi', () => ({
  synthesizeTTSAudio: vi.fn(),
  stopChatStream: vi.fn().mockResolvedValue({ stopped: true }),
}))

const mockedSynthesizeTTSAudio = vi.mocked(synthesizeTTSAudio)

function buildMessage(overrides: Partial<ApiSchema<'ChatMessageData'>> = {}): ApiSchema<'ChatMessageData'> {
  return {
    id: 'msg-assistant-1',
    session_id: 'session-1',
    branch_id: 'branch-1',
    parent_message_id: null,
    role: 'assistant',
    content: '“夜雨落在了霓虹塔顶。”她抬起眼望向远方。',
    thinking_content: '',
    status: 'completed',
    finish_reason: 'stop',
    model_key: 'claude-3.7-sonnet',
    input_tokens: 1280,
    output_tokens: 342,
    charged_amount: 12,
    charged_currency: 'star',
    run_id: 'run-1',
    context_trace_json: {},
    created_at: '2026-03-01T12:00:00Z',
    ...overrides,
  }
}

describe('chat-workbench/stream', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useChatRuntimeStore.getState().resetStreamState()
  })

  afterEach(() => {
    cleanup()
    useChatRuntimeStore.getState().resetStreamState()
  })

  it('renders thinking chain toggle, context trace badges, and quick actions in ChatStreamCanvas', () => {
    const onFork = vi.fn()
    const onTruncate = vi.fn()
    const onDelete = vi.fn()
    const onSpeak = vi.fn()
    const onInspectWorldbook = vi.fn()

    const message = buildMessage({
      thinking_content: '第一步：核对角色背景设定；第二步：维持冷冽克制的语调。',
      context_trace_json: {
        hit_worldbook_ids: ['wb-1', 'wb-2'],
        hit_entry_ids: ['entry-1', 'entry-2', 'entry-3'],
        active_mod_ids: ['mod-1'],
      },
    })

    render(
      <ChatStreamCanvas
        sessionId="session-1"
        characterName="洛汐"
        messages={[message]}
        onForkFromMessage={onFork}
        onTruncateUntilMessage={onTruncate}
        onDeleteMessage={onDelete}
        onSpeakMessage={onSpeak}
        onInspectWorldbook={onInspectWorldbook}
      />,
    )

    // 思考链默认折叠，点击后展开
    expect(screen.queryByText(/核对角色背景设定/)).toBeNull()
    const thinkingToggle = screen.getByRole('button', { name: /模型思考链/ })
    fireEvent.click(thinkingToggle)
    expect(screen.getByText(/核对角色背景设定/)).toBeTruthy()

    // 上下文追踪徽标与点击跳转 Inspector
    const worldbookChip = screen.getByRole('button', { name: /查看命中的 2 本世界书/ })
    expect(worldbookChip.textContent).toContain('世界书 2')
    expect(screen.getByText('Mod 1')).toBeTruthy()
    expect(screen.getByText(/Token 1,280 \/ 342/)).toBeTruthy()
    expect(screen.getByText(/12 星元/)).toBeTruthy()

    fireEvent.click(worldbookChip)
    expect(onInspectWorldbook).toHaveBeenCalledTimes(1)

    // 消息级快捷操作条
    fireEvent.click(screen.getByRole('button', { name: '朗读此消息' }))
    expect(onSpeak).toHaveBeenCalledWith(message)

    fireEvent.click(screen.getByRole('button', { name: '从此分叉剧情' }))
    expect(onFork).toHaveBeenCalledWith(message.id)

    fireEvent.click(screen.getByRole('button', { name: '回溯至此节点' }))
    expect(onTruncate).toHaveBeenCalledWith(message.id)

    fireEvent.click(screen.getByRole('button', { name: '删除此消息' }))
    expect(onDelete).toHaveBeenCalledWith(message.id)
  })

  it('isolates html-card and mvu-card blocks inside SandboxFrame without allow-same-origin', () => {
    const htmlCardMsg = buildMessage({
      id: 'msg-card-1',
      content: [
        '当前状态已更新：',
        '```html-card',
        '<div class="status-panel"><strong>好感度：85</strong></div>',
        '```',
        '<div class="mvu-card"><div class="row">体力：92/100</div></div>',
      ].join('\n'),
    })

    const { container } = render(
      <ChatStreamCanvas
        sessionId="session-1"
        characterName="洛汐"
        messages={[htmlCardMsg]}
        onForkFromMessage={vi.fn()}
        onTruncateUntilMessage={vi.fn()}
        onDeleteMessage={vi.fn()}
        onSpeakMessage={vi.fn()}
      />,
    )

    const iframes = Array.from(container.querySelectorAll('iframe'))
    expect(iframes).toHaveLength(2)

    for (const iframe of iframes) {
      const sandboxAttr = iframe.getAttribute('sandbox') ?? ''
      expect(sandboxAttr).toBe('allow-scripts')
      expect(sandboxAttr).not.toContain('allow-same-origin')
      const srcDoc = iframe.getAttribute('srcdoc') ?? ''
      expect(srcDoc).toContain("default-src 'none'")
    }
    expect(iframes[0]?.getAttribute('srcdoc')).toContain('好感度：85')
    expect(iframes[1]?.getAttribute('srcdoc')).toContain('体力：92/100')
  })

  it('updates StreamingBubble incrementally from chatRuntimeStore and invokes stopActiveStream', () => {
    const stopSpy = vi.fn().mockResolvedValue(undefined)
    const retrySpy = vi.fn()
    const inspectSpy = vi.fn()

    useChatRuntimeStore.setState({
      isStreaming: true,
      activeSessionId: 'session-stream',
      activeStreamId: 'stream-42',
      pendingUserPrompt: '请描述雨夜钟楼的线索',
      streamingText: '霓虹映照在湿润的石阶上',
      thinkingText: '正在检索钟楼相关世界书条目',
      hitWorldbookIds: ['wb-clocktower'],
      lastError: null,
      stopActiveStream: stopSpy,
    })

    render(
      <StreamingBubble
        sessionId="session-stream"
        characterName="洛汐"
        onInspectWorldbook={inspectSpy}
        onRetryLastPrompt={retrySpy}
      />,
    )

    expect(screen.getByText('请描述雨夜钟楼的线索')).toBeTruthy()
    expect(screen.getByText('霓虹映照在湿润的石阶上')).toBeTruthy()

    const wbBtn = screen.getByRole('button', { name: /本轮命中 1 本世界书/ })
    fireEvent.click(wbBtn)
    expect(inspectSpy).toHaveBeenCalledTimes(1)

    // 验证增量流式文本独立更新
    act(() => {
      useChatRuntimeStore.setState({
        streamingText: '霓虹映照在湿润的石阶上，钟楼指针停在零点。',
      })
    })
    expect(screen.getByText('霓虹映照在湿润的石阶上，钟楼指针停在零点。')).toBeTruthy()

    // 点击「停止生成」触发 stopActiveStream
    fireEvent.click(screen.getByRole('button', { name: '停止生成' }))
    expect(stopSpy).toHaveBeenCalledTimes(1)

    // 切换为失败错误态，验证退款说明与重发按钮
    act(() => {
      useChatRuntimeStore.setState({
        isStreaming: false,
        lastError: '上游模型超时（已自动全额退回预冻结额度）',
      })
    })
    expect(screen.getByRole('alert')).toBeTruthy()
    expect(screen.getByText(/系统已确认自动全额退款/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '重发' }))
    expect(retrySpy).toHaveBeenCalledWith('请描述雨夜钟楼的线索')
  })

  it('prevents accidental send during Chinese IME composition and switches to stop button when streaming', async () => {
    const onSend = vi.fn().mockResolvedValue(undefined)
    const onOpenModelSelector = vi.fn()
    const stopSpy = vi.fn().mockResolvedValue(undefined)

    render(
      <ChatComposerBar
        sessionId="session-compose"
        activeModelName="DeepSeek V3"
        activeModelCost="约 4 星元/轮"
        onSend={onSend}
        onOpenModelSelector={onOpenModelSelector}
      />,
    )

    const textarea = screen.getByLabelText('输入对话内容') as HTMLTextAreaElement
    fireEvent.change(textarea, { target: { value: '测试中文输入法' } })

    // 模拟 IME 组合态按下 Enter：严禁误发送
    fireEvent.compositionStart(textarea)
    fireEvent.keyDown(textarea, { key: 'Enter', isComposing: true, keyCode: 229 })
    expect(onSend).not.toHaveBeenCalled()

    // Shift+Enter 换行不发送
    fireEvent.compositionEnd(textarea)
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: true })
    expect(onSend).not.toHaveBeenCalled()

    // 组合结束后按 Enter 正常发送并清空输入
    fireEvent.keyDown(textarea, { key: 'Enter' })
    await waitFor(() => {
      expect(onSend).toHaveBeenCalledWith('测试中文输入法')
    })
    await waitFor(() => {
      expect(textarea.value).toBe('')
    })

    // 模型胶囊按钮点击生效
    fireEvent.click(screen.getByRole('button', { name: '切换对话模型' }))
    expect(onOpenModelSelector).toHaveBeenCalledTimes(1)

    // 流式态切换为「停止生成」按钮
    act(() => {
      useChatRuntimeStore.setState({
        isStreaming: true,
        activeSessionId: 'session-compose',
        stopActiveStream: stopSpy,
      })
    })
    const stopBtn = screen.getByRole('button', { name: '停止生成' })
    fireEvent.click(stopBtn)
    expect(stopSpy).toHaveBeenCalledTimes(1)
  })

  it('synthesizes TTS audio and revokes object URL plus pauses audio cleanly on unmount', async () => {
    const fakeBlob = new Blob(['fake-mp3-audio'], { type: 'audio/mpeg' })
    mockedSynthesizeTTSAudio.mockResolvedValueOnce(fakeBlob)

    const createObjectUrlSpy = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:naro-tts-1')
    const revokeObjectUrlSpy = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined)
    const playSpy = vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined)
    const pauseSpy = vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => undefined)

    const onClearSpeaking = vi.fn()
    const onSelectVoice = vi.fn()
    const onToggleBgm = vi.fn()

    const voices: ApiSchema<'TTSVoiceItem'>[] = [
      {
        voice_id: 'zh-CN-XiaoxiaoNeural',
        display_name: '晓晓',
        gender: 'Female',
        locale: 'zh-CN',
        style_tags: ['温柔'],
      },
      {
        voice_id: 'zh-CN-YunxiNeural',
        display_name: '云希',
        gender: 'Male',
        locale: 'zh-CN',
        style_tags: ['磁性'],
      },
    ]

    const { unmount } = render(
      <MediaAudioBar
        sessionId="session-audio"
        voices={voices}
        selectedVoice="zh-CN-XiaoxiaoNeural"
        bgmEnabled={true}
        speakingText="欢迎回到叙梦世界。"
        onClearSpeaking={onClearSpeaking}
        onSelectVoice={onSelectVoice}
        onToggleBgm={onToggleBgm}
      />,
    )

    await waitFor(() => {
      expect(mockedSynthesizeTTSAudio).toHaveBeenCalledWith(
        { text: '欢迎回到叙梦世界。', voice: 'zh-CN-XiaoxiaoNeural' },
        expect.any(AbortSignal),
      )
    })

    await waitFor(() => {
      expect(createObjectUrlSpy).toHaveBeenCalledWith(fakeBlob)
      expect(playSpy).toHaveBeenCalled()
    })

    // 切换环境音与音色偏好
    fireEvent.click(screen.getByRole('button', { name: '关闭环境音 BGM' }))
    expect(onToggleBgm).toHaveBeenCalledWith(false)

    fireEvent.change(screen.getByLabelText('选择朗读音色'), {
      target: { value: 'zh-CN-YunxiNeural' },
    })
    expect(onSelectVoice).toHaveBeenCalledWith('zh-CN-YunxiNeural')

    // 卸载时必须暂停播放并释放 ObjectURL
    unmount()
    expect(pauseSpy).toHaveBeenCalled()
    expect(revokeObjectUrlSpy).toHaveBeenCalledWith('blob:naro-tts-1')

    createObjectUrlSpy.mockRestore()
    revokeObjectUrlSpy.mockRestore()
    playSpy.mockRestore()
    pauseSpy.mockRestore()
  })

  it('renders light rich HTML via SafeHtml and toggles scroll-to-bottom button when scrolled up', () => {
    const richMsg = buildMessage({
      id: 'msg-rich-1',
      content: '<p><strong>序幕开启</strong><em>微风掠过钟楼</em></p>',
    })

    const { container } = render(
      <ChatStreamCanvas
        sessionId="session-scroll"
        characterName="洛汐"
        messages={[richMsg]}
        onForkFromMessage={vi.fn()}
        onTruncateUntilMessage={vi.fn()}
        onDeleteMessage={vi.fn()}
        onSpeakMessage={vi.fn()}
      />,
    )

    expect(screen.getByText('序幕开启')).toBeTruthy()
    expect(screen.getByText('微风掠过钟楼')).toBeTruthy()
    expect(container.querySelector('iframe')).toBeNull()

    const viewport = screen.getByTestId('chat-stream-scroll-viewport')
    Object.defineProperty(viewport, 'scrollHeight', { value: 2000, configurable: true })
    Object.defineProperty(viewport, 'clientHeight', { value: 500, configurable: true })
    Object.defineProperty(viewport, 'scrollTop', { value: 400, writable: true, configurable: true })

    fireEvent.scroll(viewport)
    const backToBottomBtn = screen.getByRole('button', { name: '回到底部' })
    expect(backToBottomBtn).toBeTruthy()

    fireEvent.click(backToBottomBtn)
    expect(screen.queryByRole('button', { name: '回到底部' })).toBeNull()
  })
})
