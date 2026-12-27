import { AlertCircle, BookOpen, RefreshCw, Sparkles, Square, X } from 'lucide-react'
import { Button } from '@/components/primitives/Button'
import { Badge } from '@/components/primitives/Card'
import { ThinkingBlock } from '@/features/chat-workbench/stream/MessageBlockRegistry'
import { useChatRuntimeStore } from '@/stores/chatRuntimeStore'

export interface StreamingBubbleProps {
  sessionId: string
  characterName: string
  characterAvatarUrl?: string
  userName?: string
  onInspectWorldbook?: () => void
  onRetryLastPrompt?: (prompt: string) => void
}

/**
 * SSE 高频瞬态流式打字机气泡：
 * 唯一允许订阅 `streamingText` 与 `thinkingText` 的前端组件，避免增量分片触发消息列表重渲染。
 */
export function StreamingBubble({
  sessionId,
  characterName,
  characterAvatarUrl,
  userName = '你',
  onInspectWorldbook,
  onRetryLastPrompt,
}: StreamingBubbleProps) {
  const isStreaming = useChatRuntimeStore((state) => state.isStreaming)
  const activeSessionId = useChatRuntimeStore((state) => state.activeSessionId)
  const pendingUserPrompt = useChatRuntimeStore((state) => state.pendingUserPrompt)
  const streamingText = useChatRuntimeStore((state) => state.streamingText)
  const thinkingText = useChatRuntimeStore((state) => state.thinkingText)
  const hitWorldbookIds = useChatRuntimeStore((state) => state.hitWorldbookIds)
  const lastError = useChatRuntimeStore((state) => state.lastError)
  const stopActiveStream = useChatRuntimeStore((state) => state.stopActiveStream)
  const resetStreamState = useChatRuntimeStore((state) => state.resetStreamState)

  const isCurrentSession = activeSessionId === sessionId
  if (!isCurrentSession || (!isStreaming && !lastError)) {
    return null
  }

  const charInitial = (characterName || 'N').slice(0, 1).toUpperCase()
  const userInitial = (userName || '你').slice(0, 1).toUpperCase()
  const hasRefundHint = Boolean(lastError && /退回|退款/.test(lastError))

  return (
    <section aria-live="polite" className="flex w-full min-w-0 flex-col gap-3 py-2">
      {isStreaming && pendingUserPrompt.trim() ? (
        <div className="flex w-full min-w-0 flex-row-reverse items-start gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-white/[0.14] bg-white/[0.08] text-xs font-semibold text-[var(--naro-text)]">
            <span aria-hidden="true">{userInitial}</span>
          </div>
          <div className="flex min-w-0 flex-1 flex-col items-end gap-1.5">
            <div className="flex items-center gap-2">
              <Badge tone="neutral">发送中</Badge>
              <span className="text-xs font-semibold text-[var(--naro-text)]">{userName}</span>
            </div>
            <div className="max-w-[88%] rounded-2xl border border-amber-400/25 bg-amber-500/[0.08] px-4 py-3 text-[14.5px] leading-[1.75] text-[var(--naro-text)]">
              <p className="m-0 whitespace-pre-wrap break-words">{pendingUserPrompt}</p>
            </div>
          </div>
        </div>
      ) : null}

      {isStreaming ? (
        <div className="flex w-full min-w-0 items-start gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-amber-400/35 bg-[var(--naro-amber-soft)] text-xs font-semibold text-[var(--naro-amber-bright)]">
            {characterAvatarUrl ? (
              <img src={characterAvatarUrl} alt={characterName} className="h-full w-full object-cover" />
            ) : (
              <span aria-hidden="true">{charInitial}</span>
            )}
          </div>

          <div className="flex min-w-0 flex-1 flex-col gap-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-semibold text-[var(--naro-text)]">{characterName}</span>
                <Badge tone="amber">
                  <Sparkles className="h-3 w-3 animate-pulse" aria-hidden="true" />
                  生成中
                </Badge>
                {hitWorldbookIds.length > 0 ? (
                  <Button
                    variant="subtle"
                    size="sm"
                    onClick={() => onInspectWorldbook?.()}
                    aria-label={`本轮命中 ${hitWorldbookIds.length} 本世界书`}
                    className="h-6 rounded-full border border-amber-400/30 bg-[var(--naro-amber-soft)] px-2.5 text-[11px] tabular-nums text-[var(--naro-amber-bright)] hover:bg-amber-500/20"
                  >
                    <BookOpen className="h-3 w-3" aria-hidden="true" />
                    命中 {hitWorldbookIds.length} 本世界书
                  </Button>
                ) : null}
              </div>

              <Button
                variant="danger"
                size="sm"
                aria-label="停止生成"
                onClick={() => {
                  void stopActiveStream()
                }}
              >
                <Square className="h-3 w-3 fill-current" aria-hidden="true" />
                停止生成
              </Button>
            </div>

            <div className="flex min-w-0 flex-col gap-3 rounded-2xl border border-amber-400/25 bg-[var(--naro-surface)] px-4 py-3.5 shadow-[0_0_28px_rgba(245,158,11,0.08)]">
              {thinkingText.trim() ? (
                <ThinkingBlock content={thinkingText} defaultOpen={false} isStreaming={!streamingText} />
              ) : null}

              {streamingText ? (
                <p className="m-0 whitespace-pre-wrap break-words text-[14.5px] leading-[1.75] text-[var(--naro-text)]">
                  <span>{streamingText}</span>
                  <span
                    aria-hidden="true"
                    className="ml-0.5 inline-block h-4 w-1.5 animate-pulse rounded-xs bg-[var(--naro-amber-bright)] align-middle"
                  />
                </p>
              ) : (
                <div className="flex items-center gap-2 py-1 text-xs text-[var(--naro-text-muted)]">
                  <span
                    aria-hidden="true"
                    className="inline-block h-2 w-2 animate-pulse rounded-full bg-[var(--naro-amber-bright)]"
                  />
                  <span>{thinkingText.trim() ? '正在组织叙事回复…' : '正在检索世界书并连接模型…'}</span>
                </div>
              )}
            </div>
          </div>
        </div>
      ) : null}

      {!isStreaming && lastError ? (
        <div
          role="alert"
          className="flex flex-col gap-3 rounded-2xl border border-red-400/30 bg-[var(--naro-danger-soft)] px-4 py-3.5"
        >
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--naro-danger)]" aria-hidden="true" />
            <div className="flex min-w-0 flex-1 flex-col gap-1">
              <p className="m-0 text-sm font-medium text-red-100">{lastError}</p>
              <p className="m-0 text-xs text-red-200/80">
                {hasRefundHint
                  ? '系统已确认自动全额退款，预冻结余额已原路返还至钱包。'
                  : '若本轮未产生有效结算，系统会自动释放预冻结额度，可在钱包流水中核对。'}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2">
            {pendingUserPrompt.trim() && onRetryLastPrompt ? (
              <Button
                variant="primary"
                size="sm"
                onClick={() => {
                  const retryPrompt = pendingUserPrompt
                  resetStreamState()
                  onRetryLastPrompt(retryPrompt)
                }}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                重发
              </Button>
            ) : null}
            <Button variant="subtle" size="sm" aria-label="关闭错误提示" onClick={() => resetStreamState()}>
              <X className="h-3.5 w-3.5" aria-hidden="true" />
              关闭
            </Button>
          </div>
        </div>
      ) : null}
    </section>
  )
}
