import { ArrowRight, BarChart3, Clock, Compass, MessageSquare, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { Button } from '@/components/primitives/Button'
import { Badge, Skeleton, SurfaceCard } from '@/components/primitives/Card'
import { getCategoryLabel } from '@/features/market/marketConstants'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'
import { formatRelativeTime } from '@/utils/sanitize'

const BAR_HEIGHT_CLASSES = ['h-1', 'h-3', 'h-5', 'h-7', 'h-9', 'h-12', 'h-16', 'h-20', 'h-24'] as const
const SKELETON_BAR_KEYS = ['b1', 'b2', 'b3', 'b4', 'b5', 'b6', 'b7'] as const

function resolveBarHeightClass(count: number, maxCount: number): string {
  if (count <= 0 || maxCount <= 0) return BAR_HEIGHT_CLASSES[0]
  const ratio = Math.min(1, count / maxCount)
  const level = Math.min(BAR_HEIGHT_CLASSES.length - 1, Math.max(1, Math.ceil(ratio * (BAR_HEIGHT_CLASSES.length - 1))))
  return BAR_HEIGHT_CLASSES[level] ?? BAR_HEIGHT_CLASSES[1]
}

function resolveBarToneClass(isToday: boolean, count: number): string {
  if (isToday) {
    return count > 0
      ? 'bg-gradient-to-t from-amber-500 to-amber-300 shadow-[0_0_16px_rgba(245,158,11,0.38)]'
      : 'bg-amber-400/45'
  }
  return count > 0 ? 'bg-white/[0.24] group-hover:bg-amber-400/55' : 'bg-white/[0.08]'
}

function resolveCountToneClass(isToday: boolean, count: number): string {
  if (isToday) return 'font-semibold text-[var(--naro-amber-bright)]'
  return count > 0 ? 'text-[var(--naro-text-secondary)]' : 'text-[var(--naro-text-muted)]/60'
}

function formatShortDay(day: string): string {
  return /^\d{4}-\d{2}-\d{2}$/.test(day) ? `${day.slice(5, 7)}/${day.slice(8, 10)}` : day
}

function buildFallbackDailyCounts(): ApiSchema<'ChatDailyActivityPoint'>[] {
  const now = new Date()
  return Array.from({ length: 7 }, (_, idx) => {
    const date = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() - (6 - idx)))
    return { day: date.toISOString().slice(0, 10), message_count: 0 }
  })
}

export interface HistoryActivityHeroProps {
  activity?: ApiSchema<'ChatSessionActivityData'>
  loading?: boolean
  onOpenSession: (sessionId: string) => void
  onExploreMarket: () => void
}

/**
 * 历史工作台顶部双卡 Hero：
 * 左侧承接「最近 · 上次停在这里」续玩入口，右侧呈现「本周对话」近 7 日离散高度柱状图与会话统计。
 */
export function HistoryActivityHero({
  activity,
  loading = false,
  onOpenSession,
  onExploreMarket,
}: HistoryActivityHeroProps) {
  const [failedCoverUrl, setFailedCoverUrl] = useState<string | null>(null)

  if (loading) {
    return (
      <section aria-busy="true" aria-label="加载续玩概览与活跃统计" className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <SurfaceCard className="flex min-h-56 flex-col justify-between gap-4 lg:col-span-7">
          <Skeleton className="h-24 w-3/4" />
          <Skeleton className="h-10 w-36" />
        </SurfaceCard>
        <SurfaceCard className="flex min-h-56 flex-col justify-between gap-4 lg:col-span-5">
          <Skeleton className="h-12 w-full" />
          <div className="grid grid-cols-7 items-end gap-2">
            {SKELETON_BAR_KEYS.map((key) => (
              <Skeleton key={key} className="h-20 w-full" />
            ))}
          </div>
        </SurfaceCard>
      </section>
    )
  }

  const latest = activity?.latest_session ?? null
  const coverUrl = latest?.character?.avatar_url?.trim() || ''
  const showCoverImage = Boolean(coverUrl) && failedCoverUrl !== coverUrl
  const characterName = latest?.character?.name ?? '未命名角色'
  const categoryLabel = latest?.character?.category ? getCategoryLabel(latest.character.category) : ''
  const monogram = (characterName.trim().slice(0, 1) || '梦').toUpperCase()
  const rawDaily = activity?.daily_counts ?? []
  const dailyPoints = rawDaily.length > 0 ? rawDaily.slice(-7) : buildFallbackDailyCounts()
  const maxDailyCount = dailyPoints.reduce((max, item) => Math.max(max, item.message_count ?? 0), 0)

  return (
    <section aria-label="续玩入口与本周活跃统计" className="grid grid-cols-1 gap-4 lg:grid-cols-12">
      <SurfaceCard
        padded={false}
        className="relative flex min-h-56 flex-col justify-between overflow-hidden border-amber-400/20 lg:col-span-7"
      >
        {latest && showCoverImage ? (
          <div aria-hidden="true" className="pointer-events-none absolute inset-y-0 right-0 w-3/5 sm:w-1/2">
            <img
              src={coverUrl}
              alt=""
              loading="eager"
              decoding="async"
              onError={() => setFailedCoverUrl(coverUrl)}
              className="h-full w-full object-cover object-center opacity-55"
            />
            <div className="absolute inset-0 bg-gradient-to-r from-[#121216] via-[#121216]/75 to-[#121216]/25" />
            <div className="absolute inset-0 bg-gradient-to-t from-[#121216] via-transparent to-[#121216]/40" />
          </div>
        ) : (
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 bg-[radial-gradient(480px_circle_at_88%_28%,rgba(245,158,11,0.16),transparent_62%)]"
          >
            {latest ? (
              <span className="absolute right-6 top-1/2 -translate-y-1/2 select-none font-serif text-8xl font-semibold text-amber-200/[0.08]">
                {monogram}
              </span>
            ) : null}
          </div>
        )}

        <div className="relative z-10 flex h-full flex-col justify-between gap-5 p-5 sm:p-6">
          <div className="flex max-w-xl flex-col gap-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="amber">
                <Sparkles className="h-3 w-3" aria-hidden="true" />
                最近 · 上次停在这里
              </Badge>
              {latest && categoryLabel ? <Badge tone="neutral">{categoryLabel}</Badge> : null}
            </div>

            {latest ? (
              <>
                <h2 className="m-0 line-clamp-2 text-xl font-semibold tracking-tight text-[var(--naro-text)] sm:text-2xl">
                  {latest.title}
                </h2>
                <div className="flex flex-wrap items-center gap-x-3.5 gap-y-1 text-xs text-[var(--naro-text-muted)]">
                  <span className="font-medium text-[var(--naro-text)]">{characterName}</span>
                  <span className="inline-flex items-center gap-1 tabular-nums">
                    <MessageSquare className="h-3.5 w-3.5" aria-hidden="true" />
                    {(latest.message_count ?? 0).toLocaleString('zh-CN')} 条消息
                  </span>
                  <span className="inline-flex items-center gap-1 tabular-nums">
                    <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                    {formatRelativeTime(latest.last_message_at ?? latest.updated_at)}
                  </span>
                </div>
              </>
            ) : (
              <>
                <h2 className="m-0 text-xl font-semibold tracking-tight text-[var(--naro-text)] sm:text-2xl">
                  开启你的第一场沉浸剧场
                </h2>
                <p className="m-0 text-xs leading-relaxed text-[var(--naro-text-muted)]">
                  前往角色广场挑选感兴趣的角色卡展开对话，每次叙事进度与分支脉络都会自动收录在这里。
                </p>
              </>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {latest ? (
              <Button variant="primary" size="md" onClick={() => onOpenSession(latest.id)}>
                继续上次剧场
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Button>
            ) : (
              <Button variant="primary" size="md" onClick={onExploreMarket}>
                <Compass className="h-4 w-4" aria-hidden="true" />
                探索角色广场
              </Button>
            )}
          </div>
        </div>
      </SurfaceCard>

      <SurfaceCard className="flex min-h-56 flex-col justify-between gap-4 lg:col-span-5">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="flex flex-col gap-1">
            <div className="flex items-center gap-1.5 text-xs font-medium text-[var(--naro-text-secondary)]">
              <BarChart3 className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />
              <span>本周对话</span>
            </div>
            <div className="flex items-baseline gap-1.5">
              <span className="text-3xl font-bold tracking-tight tabular-nums text-[var(--naro-text)]">
                {(activity?.week_total_messages ?? 0).toLocaleString('zh-CN')}
              </span>
              <span className="text-xs text-[var(--naro-text-muted)]">条消息</span>
            </div>
          </div>
          <Badge tone="neutral" className="tabular-nums">
            活跃 {(activity?.active_sessions ?? 0).toLocaleString('zh-CN')} · 归档{' '}
            {(activity?.archived_sessions ?? 0).toLocaleString('zh-CN')}
          </Badge>
        </div>

        <div className="grid grid-cols-7 items-end gap-2" role="list" aria-label="本周对话 7 日活跃柱状图">
          {dailyPoints.map((point, index) => {
            const count = point.message_count ?? 0
            const isToday = index === dailyPoints.length - 1
            const barClass = cn(
              'w-full max-w-6 rounded-t-md transition-colors duration-200',
              resolveBarHeightClass(count, maxDailyCount),
              resolveBarToneClass(isToday, count),
            )
            const dayTone = isToday ? 'font-semibold text-[var(--naro-amber-bright)]' : 'text-[var(--naro-text-muted)]'

            return (
              <div
                key={point.day}
                role="listitem"
                data-day={point.day}
                data-today={isToday ? 'true' : undefined}
                title={`${point.day}：${count.toLocaleString('zh-CN')} 条消息`}
                className="group flex flex-col items-center gap-1.5"
              >
                <span className={cn('text-[10px] leading-none tabular-nums', resolveCountToneClass(isToday, count))}>
                  {count}
                </span>
                <div className="flex h-24 w-full items-end justify-center rounded-lg bg-white/[0.03] px-1">
                  <div aria-hidden="true" className={barClass} />
                </div>
                <span className={cn('text-[10px] leading-none tabular-nums', dayTone)}>
                  {formatShortDay(point.day)}
                </span>
              </div>
            )
          })}
        </div>
      </SurfaceCard>
    </section>
  )
}
