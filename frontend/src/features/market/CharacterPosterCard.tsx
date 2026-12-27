import { Flame, MessageSquare, Star, Zap } from 'lucide-react'
import { type MouseEvent, useState } from 'react'
import { Link } from 'react-router'
import { Button } from '@/components/primitives/Button'
import { Badge } from '@/components/primitives/Card'
import { POSTER_CARD_STYLES as S } from '@/features/market/marketConstants'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'
import { formatCompactNumber } from '@/utils/sanitize'

export interface CharacterPosterCardProps {
  item: ApiSchema<'CharacterListItem'>
  selectedTags?: ReadonlyArray<string>
  quickChatPending?: boolean
  onTagClick?: (tag: string) => void
  onCreatorClick?: (creatorName: string) => void
  onQuickChat?: (item: ApiSchema<'CharacterListItem'>) => void
  className?: string
}

function stopAndRun(event: MouseEvent, action: () => void): void {
  event.stopPropagation()
  action()
}

/**
 * 3:4 高密度电影感角色海报卡片。
 * 外层 `<article>` 叠加全卡背景 `<Link>` 与前景 `pointer-events-none` 分层，零链接嵌套按钮违规，
 * 支持创作者胶囊筛选、热度与 `18+` 标识、对话/消息/评分统计、`#标签` 筛选及桌面端悬停「立即对话」。
 */
export function CharacterPosterCard({
  item,
  selectedTags = [],
  quickChatPending = false,
  onTagClick,
  onCreatorClick,
  onQuickChat,
  className,
}: CharacterPosterCardProps) {
  const [imageFailed, setImageFailed] = useState(false)

  const coverUrl = item.avatar_url?.trim() || ''
  const showCover = Boolean(coverUrl) && !imageFailed
  const allTags = item.tags ?? []
  const displayTags = allTags.slice(0, 2)
  const overflowCount = Math.max(0, allTags.length - displayTags.length)
  const rating = Number(item.metrics?.average_rating ?? 0)
  const chatCount = Number(item.metrics?.chat_count ?? 0)
  const msgCount = Number(item.metrics?.message_count ?? 0)
  const hotScore = Number(item.metrics?.hot_score ?? 0)
  const monogram = (item.name.trim().slice(0, 1) || '梦').toUpperCase()

  return (
    <article className={cn(S.frame, className)}>
      {showCover ? (
        <img
          key={coverUrl}
          src={coverUrl}
          alt={`${item.name} 角色海报`}
          loading="lazy"
          decoding="async"
          onError={() => setImageFailed(true)}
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

      <div aria-hidden="true" className={S.scrim} />
      <Link
        to={`/characters/${item.id}`}
        aria-label={`查看角色 ${item.name}`}
        className="absolute inset-0 z-10 rounded-2xl focus-visible:outline-none"
      />

      <div className="pointer-events-none absolute inset-x-2.5 top-2.5 z-20 flex items-center justify-between gap-1.5 @[210px]:inset-x-3 @[210px]:top-3">
        {onCreatorClick ? (
          <Button
            variant="subtle"
            size="sm"
            title={`筛选 @${item.creator_name} 的角色`}
            onClick={(e) => stopAndRun(e, () => onCreatorClick(item.creator_name))}
            className={cn(S.creatorBase, S.creatorHover)}
          >
            <span className="truncate">@{item.creator_name}</span>
          </Button>
        ) : (
          <span className={cn(S.creatorBase, 'inline-flex items-center truncate')}>@{item.creator_name}</span>
        )}

        <div className="flex shrink-0 items-center gap-1">
          {item.is_nsfw ? (
            <span className="inline-flex items-center rounded-full border border-rose-400/40 bg-rose-950/80 px-1.5 py-0.5 text-[10px] font-semibold text-rose-200 backdrop-blur-md">
              18+
            </span>
          ) : null}
          <span title="综合热度" className={S.hotPill}>
            <Flame className="h-3 w-3 shrink-0 text-amber-400" aria-hidden="true" />
            <span>{formatCompactNumber(hotScore)}</span>
          </span>
        </div>
      </div>

      <div className="pointer-events-none absolute inset-x-0 bottom-0 z-20 flex flex-col gap-1.5 p-2.5 @[200px]:gap-2 @[200px]:p-3.5">
        <h3 className="m-0 line-clamp-1 text-sm font-bold tracking-tight text-[var(--naro-text)] @[210px]:text-base">
          {item.name}
        </h3>

        <div className="flex flex-wrap items-center gap-2 text-[11px] tabular-nums text-[var(--naro-text-secondary)]">
          <span className="inline-flex items-center gap-0.5" title="累计对话数">
            <MessageSquare className="h-3 w-3 text-[var(--naro-text-muted)]" aria-hidden="true" />
            <span>{formatCompactNumber(chatCount)}</span>
          </span>
          <span className="inline-flex items-center gap-0.5" title="累计消息轮次">
            <Zap className="h-3 w-3 text-[var(--naro-amber)]" aria-hidden="true" />
            <span>{formatCompactNumber(msgCount)}</span>
          </span>
          {rating > 0 ? (
            <span
              className="inline-flex items-center gap-0.5 font-semibold text-[var(--naro-amber-bright)]"
              title="平均评分"
            >
              <Star className="h-3 w-3 fill-amber-400 text-amber-400" aria-hidden="true" />
              <span>{rating.toFixed(1)}</span>
            </span>
          ) : null}
        </div>

        {item.tagline ? (
          <p className="m-0 hidden text-[11px] leading-snug text-[var(--naro-text-secondary)] @[195px]:line-clamp-2 @[210px]:text-xs">
            {item.tagline}
          </p>
        ) : null}

        <div className="flex items-center justify-between gap-1.5 pt-0.5">
          <div className="flex min-w-0 items-center gap-1 overflow-hidden">
            {displayTags.map((tag) =>
              onTagClick ? (
                <Button
                  key={tag}
                  variant="subtle"
                  size="sm"
                  aria-pressed={selectedTags.includes(tag)}
                  onClick={(e) => stopAndRun(e, () => onTagClick(tag))}
                  className={cn(S.tagBase, selectedTags.includes(tag) ? S.tagActive : S.tagIdle)}
                >
                  <span className="truncate">#{tag}</span>
                </Button>
              ) : (
                <Badge
                  key={tag}
                  tone="neutral"
                  className="max-w-[6.25rem] truncate border-white/[0.14] bg-black/50 px-2 py-0.5 text-[10px]"
                >
                  #{tag}
                </Badge>
              ),
            )}
            {overflowCount > 0 ? (
              <span className="inline-flex h-6 shrink-0 items-center rounded-full border border-white/[0.12] bg-black/50 px-1.5 text-[10px] font-medium tabular-nums text-[var(--naro-text-muted)]">
                +{overflowCount}
              </span>
            ) : null}
          </div>

          {onQuickChat ? (
            <Button
              variant="primary"
              size="sm"
              loading={quickChatPending}
              onClick={(e) => stopAndRun(e, () => onQuickChat(item))}
              className={cn(
                'pointer-events-auto hidden h-7 shrink-0 rounded-full px-2.5 text-[11px] transition-opacity duration-150 md:inline-flex',
                quickChatPending ? 'opacity-100' : 'opacity-0 group-hover:opacity-100 group-focus-within:opacity-100',
              )}
            >
              立即对话
            </Button>
          ) : null}
        </div>
      </div>
    </article>
  )
}
