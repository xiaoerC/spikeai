import {
  Archive,
  ArchiveRestore,
  BookOpen,
  Check,
  Clock,
  MessageSquare,
  Pencil,
  Pin,
  PinOff,
  Trash2,
  X,
} from 'lucide-react'
import { type FormEvent, type KeyboardEvent, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { Button } from '@/components/primitives/Button'
import { Badge, SurfaceCard } from '@/components/primitives/Card'
import { Input } from '@/components/primitives/Input'
import { getCategoryLabel } from '@/features/market/marketConstants'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'
import { formatRelativeTime } from '@/utils/sanitize'

export interface SessionRowCardProps {
  session: ApiSchema<'ChatSessionSummaryData'>
  busy?: boolean
  onOpen: (sessionId: string) => void
  onTogglePin: (session: ApiSchema<'ChatSessionSummaryData'>) => void
  onToggleArchive: (session: ApiSchema<'ChatSessionSummaryData'>) => void
  onRename: (session: ApiSchema<'ChatSessionSummaryData'>, nextTitle: string) => Promise<void>
  onRequestDelete: (session: ApiSchema<'ChatSessionSummaryData'>) => void
}

/**
 * 单个对话会话条目卡片：
 * 展示角色头像、标题与元指标，支持置顶切换、归档恢复、内联重命名及触发二次确认删除。
 */
export function SessionRowCard({
  session,
  busy = false,
  onOpen,
  onTogglePin,
  onToggleArchive,
  onRename,
  onRequestDelete,
}: SessionRowCardProps) {
  const [editing, setEditing] = useState(false)
  const [draftTitle, setDraftTitle] = useState(session.title)
  const [savingTitle, setSavingTitle] = useState(false)

  useEffect(() => {
    setDraftTitle(session.title)
  }, [session.title])

  const characterName = session.character?.name ?? '未命名角色'
  const avatarUrl = session.character?.avatar_url ?? ''
  const avatarFallback = (characterName || session.title || 'N').slice(0, 1).toUpperCase()
  const messageCount = session.message_count ?? 0
  const worldbookCount = session.mounted_worldbook_ids?.length ?? 0
  const activeTimestamp = session.last_message_at ?? session.updated_at

  const handleStartEdit = () => {
    setDraftTitle(session.title)
    setEditing(true)
  }

  const handleCancelEdit = () => {
    setDraftTitle(session.title)
    setEditing(false)
  }

  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Escape') {
      handleCancelEdit()
    }
  }

  const handleSubmitRename = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const trimmed = draftTitle.trim()
    if (!trimmed || trimmed === session.title) {
      setEditing(false)
      return
    }
    setSavingTitle(true)
    try {
      await onRename(session, trimmed)
      setEditing(false)
    } finally {
      setSavingTitle(false)
    }
  }

  return (
    <SurfaceCard
      padded={false}
      className={cn(
        '@container transition-colors duration-150 hover:border-amber-400/30',
        session.is_pinned && 'border-amber-400/25 bg-amber-500/[0.03]',
        session.is_archived && 'opacity-80',
      )}
    >
      <div className="flex flex-col gap-3.5 p-4 @lg:flex-row @lg:items-center @lg:justify-between">
        <div className="flex min-w-0 flex-1 items-start gap-3.5">
          <Link
            to={`/chat/${session.id}`}
            aria-label={`进入会话 ${session.title}`}
            className="flex h-13 w-13 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-white/[0.1] bg-[var(--naro-amber-soft)] text-base font-semibold text-[var(--naro-amber-bright)] no-underline transition-transform hover:scale-[1.02]"
          >
            {avatarUrl ? (
              <img src={avatarUrl} alt={characterName} className="h-full w-full object-cover" />
            ) : (
              <span aria-hidden="true">{avatarFallback}</span>
            )}
          </Link>

          <div className="flex min-w-0 flex-1 flex-col gap-1.5">
            {editing ? (
              <form onSubmit={handleSubmitRename} className="flex flex-wrap items-center gap-2">
                <Input
                  value={draftTitle}
                  onChange={(e) => setDraftTitle(e.target.value)}
                  onKeyDown={handleKeyDown}
                  maxLength={120}
                  autoFocus
                  aria-label="编辑会话标题"
                  disabled={savingTitle}
                  className="h-8 min-w-44 flex-1 text-xs"
                />
                <Button type="submit" variant="amber" size="sm" loading={savingTitle} disabled={!draftTitle.trim()}>
                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                  保存
                </Button>
                <Button variant="ghost" size="sm" disabled={savingTitle} onClick={handleCancelEdit}>
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                  取消
                </Button>
              </form>
            ) : (
              <div className="flex flex-wrap items-center gap-2">
                <Link
                  to={`/chat/${session.id}`}
                  className="max-w-full truncate text-sm font-semibold text-[var(--naro-text)] no-underline transition-colors hover:text-[var(--naro-amber-bright)]"
                >
                  {session.title}
                </Link>
                {session.is_pinned ? (
                  <Badge tone="amber">
                    <Pin className="h-3 w-3" aria-hidden="true" />
                    置顶
                  </Badge>
                ) : null}
                {session.is_archived ? (
                  <Badge tone="outline">
                    <Archive className="h-3 w-3" aria-hidden="true" />
                    已归档
                  </Badge>
                ) : null}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-[var(--naro-text-muted)]">
              <span className="truncate font-medium text-[var(--naro-text-secondary)]">{characterName}</span>
              {session.character?.category ? (
                <Badge tone="neutral">{getCategoryLabel(session.character.category)}</Badge>
              ) : null}
              <span className="inline-flex items-center gap-1 tabular-nums">
                <MessageSquare className="h-3.5 w-3.5" aria-hidden="true" />
                {messageCount.toLocaleString('zh-CN')} 条消息
              </span>
              {worldbookCount > 0 ? (
                <span className="inline-flex items-center gap-1 tabular-nums">
                  <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
                  {worldbookCount} 本世界书
                </span>
              ) : null}
              <span className="inline-flex items-center gap-1 tabular-nums">
                <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                {formatRelativeTime(activeTimestamp)}
              </span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-end gap-1.5 shrink-0">
          <Button variant="primary" size="sm" disabled={busy || editing} onClick={() => onOpen(session.id)}>
            继续对话
          </Button>
          <Button
            variant="ghost"
            size="icon"
            aria-label={session.is_pinned ? '取消置顶' : '置顶会话'}
            title={session.is_pinned ? '取消置顶' : '置顶会话'}
            disabled={busy || editing}
            onClick={() => onTogglePin(session)}
            className="h-8 w-8"
          >
            {session.is_pinned ? (
              <PinOff className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />
            ) : (
              <Pin className="h-3.5 w-3.5" aria-hidden="true" />
            )}
          </Button>
          <Button
            variant="ghost"
            size="icon"
            aria-label="重命名会话"
            title="重命名会话"
            disabled={busy || editing}
            onClick={handleStartEdit}
            className="h-8 w-8"
          >
            <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            aria-label={session.is_archived ? '恢复会话' : '归档会话'}
            title={session.is_archived ? '恢复会话' : '归档会话'}
            disabled={busy || editing}
            onClick={() => onToggleArchive(session)}
            className="h-8 w-8"
          >
            {session.is_archived ? (
              <ArchiveRestore className="h-3.5 w-3.5 text-[var(--naro-success)]" aria-hidden="true" />
            ) : (
              <Archive className="h-3.5 w-3.5" aria-hidden="true" />
            )}
          </Button>
          <Button
            variant="danger"
            size="icon"
            aria-label="删除会话"
            title="删除会话"
            disabled={busy || editing}
            onClick={() => onRequestDelete(session)}
            className="h-8 w-8"
          >
            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
        </div>
      </div>
    </SurfaceCard>
  )
}
