import { ChevronDown, Coins, PanelRight, SendHorizontal, Sparkles, Square } from 'lucide-react'
import { type KeyboardEvent, useCallback, useLayoutEffect, useRef, useState } from 'react'
import { Button } from '@/components/primitives/Button'
import { Textarea } from '@/components/primitives/Input'
import { useChatRuntimeStore } from '@/stores/chatRuntimeStore'
import { cn } from '@/utils/cn'

const MIN_TEXTAREA_HEIGHT = 44
const MAX_TEXTAREA_HEIGHT = 168

export interface ChatComposerBarProps {
  sessionId: string
  disabled?: boolean
  activeModelName?: string
  activeModelCost?: string
  onSend: (content: string) => Promise<void>
  onOpenModelSelector: () => void
  onOpenInspector?: () => void
}

/**
 * 沉浸式底部对话输入与控制栏：
 * 支持自适应多行输入、中文 IME 组合态安全拦截、流式态一键切换「停止生成」以及模型与费用胶囊展示。
 */
export function ChatComposerBar({
  sessionId,
  disabled = false,
  activeModelName,
  activeModelCost,
  onSend,
  onOpenModelSelector,
  onOpenInspector,
}: ChatComposerBarProps) {
  const [draft, setDraft] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const textareaRef = useRef<HTMLTextAreaElement | null>(null)
  const isComposingRef = useRef(false)

  const isCurrentSessionStreaming = useChatRuntimeStore(
    (state) => state.isStreaming && state.activeSessionId === sessionId,
  )

  useLayoutEffect(() => {
    const el = textareaRef.current
    if (!el) return
    if (draft.length === 0) {
      el.style.height = `${MIN_TEXTAREA_HEIGHT}px`
      return
    }
    el.style.height = 'auto'
    const nextHeight = Math.min(MAX_TEXTAREA_HEIGHT, Math.max(MIN_TEXTAREA_HEIGHT, el.scrollHeight))
    el.style.height = `${nextHeight}px`
  }, [draft])

  const submitDraft = useCallback(async () => {
    const trimmed = draft.trim()
    if (!trimmed || disabled || isSubmitting || isCurrentSessionStreaming) {
      return
    }
    setIsSubmitting(true)
    try {
      await onSend(trimmed)
      setDraft('')
    } finally {
      setIsSubmitting(false)
    }
  }, [disabled, draft, isCurrentSessionStreaming, isSubmitting, onSend])

  const handleStopStream = useCallback(() => {
    void useChatRuntimeStore.getState().stopActiveStream()
  }, [])

  const handleKeyDown = useCallback(
    (event: KeyboardEvent<HTMLTextAreaElement>) => {
      const nativeEvent = event.nativeEvent as globalThis.KeyboardEvent & { isComposing?: boolean; keyCode?: number }
      const isComposing =
        isComposingRef.current ||
        Boolean(nativeEvent.isComposing) ||
        nativeEvent.keyCode === 229 ||
        event.key === 'Process'

      if (isComposing) {
        return
      }
      if (event.key === 'Enter' && !event.shiftKey && !event.ctrlKey && !event.metaKey && !event.altKey) {
        event.preventDefault()
        void submitDraft()
      }
    },
    [submitDraft],
  )

  const canSend = !disabled && !isSubmitting && draft.trim().length > 0

  return (
    <div className="w-full border-t border-white/[0.08] bg-[#0c0c10]/90 px-4 py-3 backdrop-blur-xl sm:px-6">
      <div className="mx-auto flex w-full max-w-[855px] flex-col gap-2">
        <div
          className={cn(
            'flex flex-col gap-2 rounded-2xl border border-white/[0.1] bg-[var(--naro-surface)] p-2.5 transition-colors',
            'focus-within:border-amber-400/40 focus-within:bg-[#14141a]',
          )}
        >
          <Textarea
            ref={textareaRef}
            value={draft}
            disabled={disabled || isSubmitting}
            rows={1}
            aria-label="输入对话内容"
            placeholder="输入对话台词或 *动作描写*…（Enter 发送，Shift+Enter 换行）"
            onChange={(event) => setDraft(event.target.value)}
            onCompositionStart={() => {
              isComposingRef.current = true
            }}
            onCompositionEnd={() => {
              isComposingRef.current = false
            }}
            onKeyDown={handleKeyDown}
            className="min-h-11 resize-none border-0 bg-transparent px-2 py-1.5 text-sm leading-relaxed focus:bg-transparent focus:ring-0"
          />

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-2">
            <div className="flex min-w-0 flex-wrap items-center gap-2">
              <Button
                variant="ghost"
                size="sm"
                onClick={onOpenModelSelector}
                aria-label="切换对话模型"
                className="max-w-full rounded-full border-white/[0.12] bg-white/[0.04] px-3 text-xs text-[var(--naro-text)]"
              >
                <Sparkles className="h-3.5 w-3.5 shrink-0 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                <span className="max-w-44 truncate">{activeModelName || '选择模型'}</span>
                <ChevronDown className="h-3.5 w-3.5 shrink-0 text-[var(--naro-text-muted)]" aria-hidden="true" />
              </Button>

              {activeModelCost ? (
                <span className="inline-flex items-center gap-1 text-[11px] tabular-nums text-[var(--naro-text-muted)]">
                  <Coins className="h-3 w-3 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                  {activeModelCost}
                </span>
              ) : null}

              {onOpenInspector ? (
                <Button
                  variant="subtle"
                  size="sm"
                  onClick={onOpenInspector}
                  aria-label="打开工作台检查面板"
                  className="rounded-full px-2.5 text-xs"
                >
                  <PanelRight className="h-3.5 w-3.5" aria-hidden="true" />
                  <span className="hidden sm:inline">工作台</span>
                </Button>
              ) : null}
            </div>

            <div className="flex items-center gap-2">
              <span className="hidden text-[11px] text-[var(--naro-text-muted)] sm:inline">
                Enter 发送 · Shift+Enter 换行
              </span>

              {isCurrentSessionStreaming ? (
                <Button variant="danger" size="md" aria-label="停止生成" onClick={handleStopStream}>
                  <Square className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
                  停止生成
                </Button>
              ) : (
                <Button
                  variant="primary"
                  size="md"
                  loading={isSubmitting}
                  disabled={!canSend}
                  aria-label="发送消息"
                  onClick={() => void submitDraft()}
                >
                  <SendHorizontal className="h-4 w-4" aria-hidden="true" />
                  发送
                </Button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
