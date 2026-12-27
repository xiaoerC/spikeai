import {
  BookOpen,
  Brain,
  Check,
  ChevronDown,
  ChevronRight,
  Coins,
  Copy,
  GitBranch,
  Layers,
  RotateCcw,
  Trash2,
  Volume2,
} from 'lucide-react'
import { memo, type ReactNode, useCallback, useMemo, useState } from 'react'
import { Button } from '@/components/primitives/Button'
import { Badge } from '@/components/primitives/Card'
import { SafeHtml } from '@/components/primitives/SafeHtml'
import { SandboxFrame } from '@/components/primitives/SandboxFrame'
import {
  type MessageBlockSegment,
  parseMessageBlocks,
  readTraceIdList,
} from '@/features/chat-workbench/stream/messageBlockParser'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'
import { formatDateTime } from '@/utils/sanitize'

export { type MessageBlockSegment, parseMessageBlocks }

const INLINE_TOKEN_RE = /(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\n]+\*|“[^”\n]+”|「[^」\n]+」|『[^』\n]+』)/g

function renderInlineFormatting(text: string, emphasizeQuotes: boolean): ReactNode[] {
  return text.split(INLINE_TOKEN_RE).map((part, idx) => {
    const key = `${idx}-${part.slice(0, 10)}`
    if (part.startsWith('`') && part.endsWith('`') && part.length >= 2) {
      return (
        <code
          key={key}
          className="rounded-md border border-white/[0.08] bg-white/[0.06] px-1.5 py-0.5 font-mono text-[12.5px] text-amber-200"
        >
          {part.slice(1, -1)}
        </code>
      )
    }
    if (part.startsWith('**') && part.endsWith('**') && part.length >= 4) {
      return (
        <strong key={key} className="font-semibold text-[var(--naro-text)]">
          {part.slice(2, -2)}
        </strong>
      )
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length >= 2) {
      return (
        <em key={key} className="italic text-[var(--naro-text-muted)]">
          {part.slice(1, -1)}
        </em>
      )
    }
    if (emphasizeQuotes && /^(?:“.*”|「.*」|『.*』)$/.test(part)) {
      return (
        <span key={key} className="font-medium text-amber-100">
          {part}
        </span>
      )
    }
    return <span key={key}>{part}</span>
  })
}

function NarrativeTextBlock({ text, emphasizeQuotes }: { text: string; emphasizeQuotes: boolean }) {
  const paragraphs = useMemo(() => text.split(/\n{2,}/).filter((block) => block.trim() !== ''), [text])
  return (
    <div className="flex flex-col gap-2.5 text-[14.5px] leading-[1.75] text-[var(--naro-text-secondary)]">
      {paragraphs.map((paragraph, pIdx) => {
        const trimmed = paragraph.trim()
        const pKey = `${pIdx}-${trimmed.slice(0, 12)}`
        if (trimmed.startsWith('>')) {
          const quoteBody = trimmed
            .split('\n')
            .map((line) => line.replace(/^>\s?/, ''))
            .join('\n')
          return (
            <blockquote
              key={pKey}
              className="m-0 whitespace-pre-wrap break-words border-l-2 border-amber-400/50 pl-3.5 text-sm italic text-[var(--naro-text)]"
            >
              {renderInlineFormatting(quoteBody, emphasizeQuotes)}
            </blockquote>
          )
        }
        return (
          <p key={pKey} className="m-0 whitespace-pre-wrap break-words">
            {renderInlineFormatting(trimmed, emphasizeQuotes)}
          </p>
        )
      })}
    </div>
  )
}

function CodeFenceBlock({ language, code }: { language: string; code: string }) {
  const [copied, setCopied] = useState(false)
  const handleCopyCode = useCallback(async () => {
    try {
      await navigator.clipboard?.writeText(code)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    } catch {
      setCopied(false)
    }
  }, [code])

  return (
    <div className="min-w-0 overflow-hidden rounded-xl border border-white/[0.1] bg-[#0c0c10]">
      <div className="flex items-center justify-between gap-2 border-b border-white/[0.08] bg-white/[0.02] px-3 py-1.5">
        <span className="font-mono text-[11px] uppercase tracking-wider text-[var(--naro-text-muted)]">{language}</span>
        <Button
          variant="subtle"
          size="sm"
          className="h-6 px-2 text-[11px]"
          aria-label="复制代码块"
          onClick={() => void handleCopyCode()}
        >
          {copied ? (
            <Check className="h-3 w-3 text-emerald-400" aria-hidden="true" />
          ) : (
            <Copy className="h-3 w-3" aria-hidden="true" />
          )}
          {copied ? '已复制' : '复制'}
        </Button>
      </div>
      <pre className="m-0 overflow-x-auto p-3.5 font-mono text-xs leading-relaxed text-[var(--naro-text)]">
        <code>{code}</code>
      </pre>
    </div>
  )
}

export interface ThinkingBlockProps {
  content: string
  defaultOpen?: boolean
  isStreaming?: boolean
}

/** 可折叠模型思考链面板，供已落盘消息与流式气泡复用。 */
export function ThinkingBlock({ content, defaultOpen = false, isStreaming = false }: ThinkingBlockProps) {
  const [expanded, setExpanded] = useState(defaultOpen)
  const trimmed = content.trim()
  if (!trimmed) return null

  return (
    <div className="rounded-xl border border-amber-400/20 bg-amber-500/[0.05]">
      <Button
        variant="subtle"
        size="sm"
        aria-expanded={expanded}
        onClick={() => setExpanded((prev) => !prev)}
        className="flex h-auto w-full items-center justify-between gap-2 rounded-xl px-3 py-2 text-left text-xs text-amber-200/90 hover:bg-amber-500/[0.08]"
      >
        <span className="flex min-w-0 items-center gap-2">
          <Brain
            className={cn('h-3.5 w-3.5 shrink-0 text-[var(--naro-amber-bright)]', isStreaming && 'animate-pulse')}
            aria-hidden="true"
          />
          <span className="font-medium">{isStreaming ? '正在深度推理…' : '模型思考链'}</span>
          <span className="text-[11px] tabular-nums text-[var(--naro-text-muted)]">{trimmed.length} 字</span>
        </span>
        {expanded ? (
          <ChevronDown className="h-3.5 w-3.5 shrink-0 text-[var(--naro-text-muted)]" aria-hidden="true" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[var(--naro-text-muted)]" aria-hidden="true" />
        )}
      </Button>
      {expanded ? (
        <div className="border-t border-amber-400/15 px-3.5 py-2.5">
          <p className="m-0 whitespace-pre-wrap break-words text-xs leading-relaxed text-[var(--naro-text-muted)]">
            {trimmed}
          </p>
        </div>
      ) : null}
    </div>
  )
}

export interface ContextTraceChipProps {
  message: ApiSchema<'ChatMessageData'>
  onInspectWorldbook?: () => void
}

/** 上下文追踪徽标栏：汇总命中世界书、激活 Mod、Token 消耗与本轮扣费，支持点击跳转 Inspector。 */
export function ContextTraceChip({ message, onInspectWorldbook }: ContextTraceChipProps) {
  const trace = message.context_trace_json
  const wbCount = readTraceIdList(trace?.hit_worldbook_ids).length
  const entryCount = readTraceIdList(trace?.hit_entry_ids).length
  const modCount = readTraceIdList(trace?.active_mod_ids).length
  const inputTokens = message.input_tokens ?? 0
  const outputTokens = message.output_tokens ?? 0
  const chargedAmount = message.charged_amount ?? 0
  const currencyLabel = message.charged_currency === 'moon' ? '月华' : '星元'

  if (!wbCount && !modCount && !inputTokens && !outputTokens && !chargedAmount && !message.model_key) return null

  return (
    <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[11px] tabular-nums">
      {wbCount > 0 ? (
        <Button
          variant="subtle"
          size="sm"
          onClick={() => onInspectWorldbook?.()}
          aria-label={`查看命中的 ${wbCount} 本世界书`}
          className="h-6 rounded-full border border-amber-400/25 bg-[var(--naro-amber-soft)] px-2.5 text-[11px] text-[var(--naro-amber-bright)] hover:bg-amber-500/20"
        >
          <BookOpen className="h-3 w-3" aria-hidden="true" />
          <span>{entryCount > 0 ? `世界书 ${wbCount} · ${entryCount} 条` : `世界书 ${wbCount}`}</span>
        </Button>
      ) : null}
      {modCount > 0 ? (
        <Button
          variant="subtle"
          size="sm"
          onClick={() => onInspectWorldbook?.()}
          aria-label={`查看激活的 ${modCount} 个 Mod`}
          className="h-6 rounded-full border border-white/[0.1] bg-white/[0.04] px-2.5 text-[11px] text-[var(--naro-text-secondary)] hover:bg-white/[0.08]"
        >
          <Layers className="h-3 w-3" aria-hidden="true" />
          <span>Mod {modCount}</span>
        </Button>
      ) : null}
      {inputTokens > 0 || outputTokens > 0 ? (
        <Badge tone="outline" className="tabular-nums">
          Token {inputTokens.toLocaleString('zh-CN')} / {outputTokens.toLocaleString('zh-CN')}
        </Badge>
      ) : null}
      {chargedAmount > 0 ? (
        <Badge tone="amber" className="tabular-nums">
          <Coins className="h-3 w-3" aria-hidden="true" />
          {chargedAmount} {currencyLabel}
        </Badge>
      ) : null}
      {message.model_key ? <Badge tone="neutral">{message.model_key}</Badge> : null}
    </div>
  )
}

function QuickActionButton({
  icon,
  label,
  ariaLabel,
  danger = false,
  onClick,
}: {
  icon: ReactNode
  label: string
  ariaLabel: string
  danger?: boolean
  onClick: () => void
}) {
  return (
    <Button
      variant="subtle"
      size="sm"
      className={cn('h-7 px-2 text-[11px]', danger && 'hover:text-[var(--naro-danger)]')}
      aria-label={ariaLabel}
      onClick={onClick}
    >
      {icon}
      {label}
    </Button>
  )
}

export interface MessageBlockRegistryProps {
  message: ApiSchema<'ChatMessageData'>
  characterName: string
  characterAvatarUrl?: string
  userName?: string
  onForkFromMessage: (messageId: string) => void
  onTruncateUntilMessage: (messageId: string) => void
  onDeleteMessage: (messageId: string) => void
  onSpeakMessage: (message: ApiSchema<'ChatMessageData'>) => void
  onInspectWorldbook?: () => void
}

/**
 * 记忆化单条对话消息块注册表：
 * 统一分派思考链折叠块、受控沙箱状态卡片、轻量富文本与纯正文，并挂载消息级快捷操作条。
 */
export const MessageBlockRegistry = memo(function MessageBlockRegistry({
  message,
  characterName,
  characterAvatarUrl,
  userName = '你',
  onForkFromMessage,
  onTruncateUntilMessage,
  onDeleteMessage,
  onSpeakMessage,
  onInspectWorldbook,
}: MessageBlockRegistryProps) {
  const [copied, setCopied] = useState(false)
  const content = message.content ?? ''
  const thinkingContent = message.thinking_content ?? ''
  const isUser = message.role === 'user'
  const isSystem = message.role === 'system'
  const segments = useMemo(() => parseMessageBlocks(content), [content])

  const handleCopyMessage = useCallback(async () => {
    try {
      await navigator.clipboard?.writeText(content)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1800)
    } catch {
      setCopied(false)
    }
  }, [content])

  const displayName = isUser ? userName : isSystem ? '系统旁白' : characterName
  const avatarInitial = (displayName || 'N').slice(0, 1).toUpperCase()

  return (
    <article
      data-message-id={message.id}
      data-message-role={message.role}
      className={cn('group flex w-full min-w-0 flex-col gap-2 py-2.5', isUser ? 'items-end' : 'items-start')}
    >
      <div className={cn('flex w-full min-w-0 items-start gap-3', isUser ? 'flex-row-reverse' : 'flex-row')}>
        <div
          className={cn(
            'flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-xl border text-xs font-semibold',
            isUser
              ? 'border-white/[0.14] bg-white/[0.08] text-[var(--naro-text)]'
              : 'border-amber-400/25 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
          )}
        >
          {!isUser && !isSystem && characterAvatarUrl ? (
            <img src={characterAvatarUrl} alt={characterName} className="h-full w-full object-cover" />
          ) : (
            <span aria-hidden="true">{avatarInitial}</span>
          )}
        </div>

        <div className={cn('flex min-w-0 flex-1 flex-col gap-2', isUser ? 'items-end' : 'items-start')}>
          <div className={cn('flex flex-wrap items-center gap-2', isUser && 'flex-row-reverse')}>
            <span className="text-xs font-semibold text-[var(--naro-text)]">{displayName}</span>
            <time className="text-[11px] tabular-nums text-[var(--naro-text-muted)]" dateTime={message.created_at}>
              {formatDateTime(message.created_at)}
            </time>
            {message.status === 'aborted' ? <Badge tone="neutral">已中止</Badge> : null}
            {message.status === 'failed' ? <Badge tone="danger">生成异常</Badge> : null}
          </div>

          <div
            className={cn(
              'flex min-w-0 flex-col gap-3 rounded-2xl border px-4 py-3.5',
              isUser
                ? 'max-w-[88%] border-amber-400/25 bg-amber-500/[0.08] text-[var(--naro-text)]'
                : isSystem
                  ? 'w-full border-dashed border-white/[0.12] bg-white/[0.02]'
                  : 'w-full border-white/[0.08] bg-[var(--naro-surface)] shadow-[0_8px_24px_rgba(0,0,0,0.28)]',
            )}
          >
            {thinkingContent.trim() ? <ThinkingBlock content={thinkingContent} /> : null}
            {segments.length > 0 ? (
              <div className="flex min-w-0 flex-col gap-3">
                {segments.map((segment, index) => {
                  const segKey = `${message.id}-seg-${index}`
                  if (segment.kind === 'sandbox-card') {
                    return (
                      <div key={segKey} className="flex min-w-0 flex-col gap-1.5">
                        <span className="text-[11px] font-medium text-[var(--naro-text-muted)]">{segment.label}</span>
                        <SandboxFrame html={segment.html} title={`${characterName} · ${segment.label}`} />
                      </div>
                    )
                  }
                  if (segment.kind === 'code') {
                    return <CodeFenceBlock key={segKey} language={segment.language} code={segment.code} />
                  }
                  if (segment.kind === 'rich-html') {
                    return <SafeHtml key={segKey} html={segment.html} />
                  }
                  return <NarrativeTextBlock key={segKey} text={segment.text} emphasizeQuotes={!isUser} />
                })}
              </div>
            ) : (
              <p className="m-0 text-xs italic text-[var(--naro-text-muted)]">（空消息内容）</p>
            )}
            {!isUser ? <ContextTraceChip message={message} onInspectWorldbook={onInspectWorldbook} /> : null}
          </div>

          <div className="flex flex-wrap items-center gap-1 opacity-85 transition-opacity duration-150 sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100">
            {content.trim() ? (
              <QuickActionButton
                icon={<Volume2 className="h-3.5 w-3.5" aria-hidden="true" />}
                label="朗读"
                ariaLabel="朗读此消息"
                onClick={() => onSpeakMessage(message)}
              />
            ) : null}
            <QuickActionButton
              icon={<GitBranch className="h-3.5 w-3.5" aria-hidden="true" />}
              label="分叉"
              ariaLabel="从此分叉剧情"
              onClick={() => onForkFromMessage(message.id)}
            />
            <QuickActionButton
              icon={<RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />}
              label="回溯"
              ariaLabel="回溯至此节点"
              onClick={() => onTruncateUntilMessage(message.id)}
            />
            <QuickActionButton
              icon={
                copied ? (
                  <Check className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                ) : (
                  <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                )
              }
              label={copied ? '已复制' : '复制'}
              ariaLabel="复制消息内容"
              onClick={() => void handleCopyMessage()}
            />
            <QuickActionButton
              icon={<Trash2 className="h-3.5 w-3.5" aria-hidden="true" />}
              label="删除"
              ariaLabel="删除此消息"
              danger
              onClick={() => onDeleteMessage(message.id)}
            />
          </div>
        </div>
      </div>
    </article>
  )
})
