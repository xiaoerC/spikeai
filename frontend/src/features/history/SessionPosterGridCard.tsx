import { Archive, ArchiveRestore, Clock, MessageSquare, Pin, PinOff, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { Button } from '@/components/primitives/Button'
import { Badge } from '@/components/primitives/Card'
import { getCategoryLabel } from '@/features/market/marketConstants'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'
import { formatRelativeTime } from '@/utils/sanitize'

export interface SessionPosterGridCardProps {
  session: ApiSchema<'ChatSessionSummaryData'>
  busy?: boolean
  onOpen: (sessionId: string) => void
  onTogglePin: (session: ApiSchema<'ChatSessionSummaryData'>) => void
  onToggleArchive: (session: ApiSchema<'ChatSessionSummaryData'>) => void
  onRequestDelete: (session: ApiSchema<'ChatSessionSummaryData'>) => void
}

/**
 * 3:4 竖版海报网格会话卡片：
 * 角色封面铺底叠加深黑渐变，展示置顶/归档状态徽标、会话元信息与底部快捷续玩操作栏。
 */
export function SessionPosterGridCard({
  session,
  busy = false,
  onOpen,
  onTogglePin,
  onToggleArchive,
  onRequestDelete,
}: SessionPosterGridCardProps) {
  const [failedCoverUrl, setFailedCoverUrl] = useState<string | null>(null)

  const characterName = session.character?.name ?? '未命名角色'
  const coverUrl = session.character?.avatar_url?.trim() || ''
  const showCoverImage = Boolean(coverUrl) && failedCoverUrl !== coverUrl
  const monogram = (characterName.trim().slice(0, 1) || session.title.trim().slice(0, 1) || '梦').toUpperCase()
  const messageCount = session.message_count ?? 0
  const activeTimestamp = session.last_message_at ?? session.updated_at
  const categoryLabel = session.character?.category ? getCategoryLabel(session.character.category) : ''

  const statusBadgeCount = Number(Boolean(session.is_pinned)) + Number(Boolean(session.is_archived))
  const showCategoryBadge = Boolean(categoryLabel) && statusBadgeCount < 2

  return (
    <article
      className={cn(
        '@container group relative aspect-[3/4] w-full overflow-hidden rounded-2xl',
        'border border-white/[0.08] bg-[var(--naro-surface)]',
        'shadow-[0_10px_28px_rgba(0,0,0,0.45)] transition-all duration-200',
        'hover:-translate-y-0.5 hover:border-amber-400/35 hover:shadow-[0_18px_40px_rgba(0,0,0,0.6)]',
        session.is_pinned && 'border-amber-400/35',
        session.is_archived && 'opacity-85',
      )}
    >
      {showCoverImage ? (
        <img
          src={coverUrl}
          alt={`${characterName} 角色封面`}
          loading="lazy"
          decoding="async"
          onError={() => setFailedCoverUrl(coverUrl)}
          className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
        />
      ) : (
        <div
          aria-hidden="true"
          className="relative flex h-full w-full items-center justify-center bg-gradient-to-br from-[#231b12] via-[#131217] to-[#0a0a0d]"
        >
          <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_30%_22%,rgba(245,158,11,0.22),transparent_56%)]" />
          <span className="select-none font-serif text-6xl font-semibold tracking-wider text-amber-200/20 transition-transform duration-300 group-hover:scale-105 @[220px]:text-7xl">
            {monogram}
          </span>
        </div>
      )}

      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#09090b] via-[#09090b]/84 via-45% to-transparent"
      />

      <div className="pointer-events-none absolute inset-x-2.5 top-2.5 flex flex-wrap items-center gap-1.5 @[210px]:inset-x-3 @[210px]:top-3">
        {session.is_pinned ? (
          <Badge tone="amber" className="bg-black/65 backdrop-blur-md">
            <Pin className="h-3 w-3" aria-hidden="true" />
            置顶
          </Badge>
        ) : null}
        {session.is_archived ? (
          <Badge
            tone="outline"
            className="border-white/[0.18] bg-black/65 text-[var(--naro-text-secondary)] backdrop-blur-md"
          >
            <Archive className="h-3 w-3" aria-hidden="true" />
            已归档
          </Badge>
        ) : null}
        {showCategoryBadge ? (
          <Badge tone="neutral" className="border-white/[0.14] bg-black/55 text-[var(--naro-text)] backdrop-blur-md">
            {categoryLabel}
          </Badge>
        ) : null}
      </div>

      <div className="absolute inset-x-0 bottom-0 flex flex-col gap-2 p-2.5 @[210px]:gap-2.5 @[210px]:p-3.5">
        <div className="flex flex-col gap-0.5">
          <Link
            to={`/chat/${session.id}`}
            className="line-clamp-2 text-sm font-semibold leading-snug text-[var(--naro-text)] no-underline transition-colors hover:text-[var(--naro-amber-bright)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400/70 @[210px]:text-base"
          >
            {session.title}
          </Link>
          <p className="m-0 truncate text-xs text-[var(--naro-text-secondary)]">{characterName}</p>
        </div>

        <div className="flex items-center justify-between gap-2 text-[11px] tabular-nums text-[var(--naro-text-muted)]">
          <span className="inline-flex shrink-0 items-center gap-1">
            <MessageSquare className="h-3 w-3" aria-hidden="true" />
            {messageCount.toLocaleString('zh-CN')} 条
          </span>
          <span className="inline-flex min-w-0 items-center gap-1">
            <Clock className="h-3 w-3 shrink-0" aria-hidden="true" />
            <span className="truncate">{formatRelativeTime(activeTimestamp)}</span>
          </span>
        </div>

        <div className="flex items-center gap-1 border-t border-white/[0.1] pt-2">
          <Button
            variant="primary"
            size="sm"
            disabled={busy}
            onClick={() => onOpen(session.id)}
            className="h-8 flex-1 px-2 text-xs"
          >
            继续对话
          </Button>
          <Button
            variant="ghost"
            size="icon"
            aria-label={session.is_pinned ? '取消置顶' : '置顶会话'}
            title={session.is_pinned ? '取消置顶' : '置顶会话'}
            disabled={busy}
            onClick={() => onTogglePin(session)}
            className="h-8 w-8 bg-black/50 backdrop-blur-sm"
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
            aria-label={session.is_archived ? '恢复会话' : '归档会话'}
            title={session.is_archived ? '恢复会话' : '归档会话'}
            disabled={busy}
            onClick={() => onToggleArchive(session)}
            className="h-8 w-8 bg-black/50 backdrop-blur-sm"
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
            disabled={busy}
            onClick={() => onRequestDelete(session)}
            className="h-8 w-8 bg-black/55 backdrop-blur-sm"
          >
            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
        </div>
      </div>
    </article>
  )
}
