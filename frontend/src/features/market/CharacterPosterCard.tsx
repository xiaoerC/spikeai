import { Flame, MessageSquare, Star } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { Badge } from '@/components/primitives/Card'
import { getCategoryLabel } from '@/features/market/marketConstants'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'
import { formatCompactNumber } from '@/utils/sanitize'

export interface CharacterPosterCardProps {
  item: ApiSchema<'CharacterListItem'>
  className?: string
}

/**
 * 3:4 电影感角色海报卡片。
 * 启用 `@container` 容器查询按自身宽度适配排版密度，整卡为单目的地导航链接，最多展示 2 枚标签与 `tabular-nums` 指标。
 */
export function CharacterPosterCard({ item, className }: CharacterPosterCardProps) {
  const [imageFailed, setImageFailed] = useState(false)

  const coverUrl = item.avatar_url?.trim() || ''
  const showCoverImage = Boolean(coverUrl) && !imageFailed
  const displayTags = (item.tags ?? []).slice(0, 2)
  const averageRating = Number(item.metrics?.average_rating ?? 0)
  const chatCount = Number(item.metrics?.chat_count ?? 0)
  const hotScore = Number(item.metrics?.hot_score ?? 0)
  const posterMonogram = (item.name.trim().slice(0, 1) || '梦').toUpperCase()
  const categoryLabel = getCategoryLabel(item.category)

  return (
    <Link
      to={`/characters/${item.id}`}
      className={cn(
        'group block min-w-0 rounded-2xl focus-visible:outline-none',
        'focus-visible:ring-2 focus-visible:ring-amber-400/70 focus-visible:ring-offset-2 focus-visible:ring-offset-[#09090b]',
        className,
      )}
    >
      <article
        className={cn(
          '@container relative aspect-[3/4] w-full overflow-hidden rounded-2xl',
          'border border-white/[0.08] bg-[var(--naro-surface)]',
          'shadow-[0_10px_28px_rgba(0,0,0,0.45)] transition-all duration-200',
          'group-hover:-translate-y-0.5 group-hover:border-amber-400/35 group-hover:shadow-[0_18px_40px_rgba(0,0,0,0.6)]',
        )}
      >
        {showCoverImage ? (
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
            <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-amber-400/35 to-transparent" />
            <span className="select-none font-serif text-6xl font-semibold tracking-wider text-amber-200/20 transition-transform duration-300 group-hover:scale-105 @[220px]:text-7xl">
              {posterMonogram}
            </span>
          </div>
        )}

        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#09090b] via-[#09090b]/72 via-35% to-transparent"
        />

        <div className="pointer-events-none absolute inset-x-2.5 top-2.5 flex items-center justify-between gap-1.5 @[210px]:inset-x-3 @[210px]:top-3">
          <span className="inline-flex max-w-[60%] items-center truncate rounded-full border border-white/[0.14] bg-black/55 px-2 py-0.5 text-[10px] font-medium text-[var(--naro-text)] backdrop-blur-md @[210px]:px-2.5 @[210px]:text-[11px]">
            {categoryLabel}
          </span>
          {averageRating > 0 ? (
            <span className="inline-flex shrink-0 items-center gap-1 rounded-full border border-amber-400/30 bg-black/60 px-2 py-0.5 text-[10px] font-semibold tabular-nums text-[var(--naro-amber-bright)] backdrop-blur-md @[210px]:text-[11px]">
              <Star className="h-3 w-3 fill-amber-400 text-amber-400" aria-hidden="true" />
              <span>{averageRating.toFixed(1)}</span>
            </span>
          ) : null}
        </div>

        <div className="absolute inset-x-0 bottom-0 flex flex-col gap-1.5 p-2.5 @[200px]:gap-2 @[200px]:p-3.5">
          <div className="flex flex-col gap-0.5">
            <h3 className="m-0 line-clamp-1 text-sm font-semibold tracking-tight text-[var(--naro-text)] @[210px]:text-base">
              {item.name}
            </h3>
            {item.tagline ? (
              <p className="m-0 line-clamp-2 text-[11px] leading-snug text-[var(--naro-text-secondary)] @[210px]:text-xs">
                {item.tagline}
              </p>
            ) : null}
          </div>

          {displayTags.length > 0 ? (
            <div className="flex flex-wrap items-center gap-1">
              {displayTags.map((tag) => (
                <Badge
                  key={tag}
                  tone="neutral"
                  className="max-w-[7.5rem] truncate border-white/[0.14] bg-black/45 px-2 py-0.5 text-[10px] text-[var(--naro-text-secondary)] backdrop-blur-xs"
                >
                  {tag}
                </Badge>
              ))}
            </div>
          ) : null}

          <div className="flex items-center justify-between gap-2 border-t border-white/[0.08] pt-1.5 text-[11px] text-[var(--naro-text-muted)]">
            <span className="min-w-0 truncate">@{item.creator_name}</span>
            <div className="flex shrink-0 items-center gap-2 tabular-nums">
              <span className="inline-flex items-center gap-0.5" title="累计对话数">
                <MessageSquare className="h-3 w-3 text-[var(--naro-text-muted)]" aria-hidden="true" />
                <span>{formatCompactNumber(chatCount)}</span>
              </span>
              <span
                className="hidden items-center gap-0.5 text-[var(--naro-amber-bright)] @[200px]:inline-flex"
                title="综合热度"
              >
                <Flame className="h-3 w-3" aria-hidden="true" />
                <span>{formatCompactNumber(hotScore)}</span>
              </span>
            </div>
          </div>
        </div>
      </article>
    </Link>
  )
}
