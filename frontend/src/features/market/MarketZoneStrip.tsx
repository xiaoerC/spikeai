import { BookOpen, Compass, Flame, Sparkles } from 'lucide-react'
import { Button } from '@/components/primitives/Button'
import { cn } from '@/utils/cn'

export interface MarketZoneStripProps {
  /** 当前分区筛选值：`false` 剧情卡、`true` 绅士卡、`null` 全部分区。 */
  isNsfw: boolean | null
  storyCount: number
  nsfwCount: number
  totalCount: number
  isLoading?: boolean
  onSelectZone: (nextIsNsfw: boolean | null) => void
  onCreateCharacter: () => void
  className?: string
}

function formatZoneCount(count: number, isLoading: boolean): string {
  if (isLoading) return '—'
  const safeCount = Number.isFinite(count) ? Math.max(0, Math.round(count)) : 0
  return safeCount.toLocaleString('zh-CN')
}

/**
 * 角色广场顶部三栏分区与工坊引导条：
 * - 移动端两列并排展示「剧情卡」与「绅士卡」，再次点击已选中卡片可切换回全部分区。
 * - 桌面端三列并排，第三栏展示全站公开角色统计与纯白「创作角色」主 CTA。
 */
export function MarketZoneStrip({
  isNsfw,
  storyCount,
  nsfwCount,
  totalCount,
  isLoading = false,
  onSelectZone,
  onCreateCharacter,
  className,
}: MarketZoneStripProps) {
  const storySelected = isNsfw === false
  const nsfwSelected = isNsfw === true
  const allSelected = isNsfw === null

  return (
    <section aria-label="内容分区导航" className={cn('grid grid-cols-2 gap-2.5 sm:gap-3 lg:grid-cols-3', className)}>
      <Button
        variant="subtle"
        size="md"
        aria-pressed={storySelected}
        onClick={() => onSelectZone(storySelected ? null : false)}
        className={cn(
          'group relative h-auto w-full flex-col items-stretch justify-between gap-2.5 overflow-hidden rounded-2xl border p-3.5 text-left whitespace-normal transition-all duration-200 sm:p-4',
          'bg-[radial-gradient(125%_120%_at_0%_0%,rgba(245,158,11,0.22),rgba(24,19,12,0.9)_54%,rgba(12,12,16,0.98)_100%)]',
          storySelected
            ? 'border-amber-400/75 ring-1 ring-amber-400/40 shadow-[0_0_28px_rgba(245,158,11,0.18)]'
            : 'border-amber-400/20 hover:border-amber-400/45',
        )}
      >
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-2">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-amber-400/35 bg-amber-500/15 text-[var(--naro-amber-bright)]">
              <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
            </span>
            <span className="text-sm font-semibold tracking-tight text-[var(--naro-text)] sm:text-base">剧情卡</span>
          </span>
          <span
            className={cn(
              'rounded-full border px-2 py-0.5 text-[10px] font-semibold tracking-wide',
              storySelected
                ? 'border-amber-300/60 bg-amber-400/20 text-amber-200'
                : 'border-amber-400/25 bg-black/35 text-[var(--naro-amber-bright)]',
            )}
          >
            {storySelected ? '已选中 · 再点全部' : '全年龄'}
          </span>
        </div>

        <div className="flex items-end justify-between gap-2">
          <span className="line-clamp-1 text-[11px] text-[var(--naro-text-secondary)] sm:text-xs">
            世界观剧场与长线分支叙事
          </span>
          <span className="shrink-0 text-sm font-bold tabular-nums text-[var(--naro-amber-bright)] sm:text-base">
            {formatZoneCount(storyCount, isLoading)} 张
          </span>
        </div>
      </Button>

      <Button
        variant="subtle"
        size="md"
        aria-pressed={nsfwSelected}
        onClick={() => onSelectZone(nsfwSelected ? null : true)}
        className={cn(
          'group relative h-auto w-full flex-col items-stretch justify-between gap-2.5 overflow-hidden rounded-2xl border p-3.5 text-left whitespace-normal transition-all duration-200 sm:p-4',
          'bg-[radial-gradient(125%_120%_at_0%_0%,rgba(225,29,72,0.24),rgba(28,12,18,0.92)_54%,rgba(12,12,16,0.98)_100%)]',
          nsfwSelected
            ? 'border-rose-400/75 ring-1 ring-rose-400/40 shadow-[0_0_28px_rgba(225,29,72,0.2)]'
            : 'border-rose-400/20 hover:border-rose-400/45',
        )}
      >
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-2">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-rose-400/35 bg-rose-500/15 text-rose-300">
              <Flame className="h-3.5 w-3.5" aria-hidden="true" />
            </span>
            <span className="text-sm font-semibold tracking-tight text-[var(--naro-text)] sm:text-base">绅士卡</span>
          </span>
          <span
            className={cn(
              'rounded-full border px-2 py-0.5 text-[10px] font-semibold tracking-wide',
              nsfwSelected
                ? 'border-rose-300/60 bg-rose-500/25 text-rose-100'
                : 'border-rose-400/35 bg-rose-950/75 text-rose-200',
            )}
          >
            {nsfwSelected ? '18+ · 再点全部' : '18+'}
          </span>
        </div>

        <div className="flex items-end justify-between gap-2">
          <span className="line-clamp-1 text-[11px] text-[var(--naro-text-secondary)] sm:text-xs">
            成人向私密剧情与高自由度互动
          </span>
          <span className="shrink-0 text-sm font-bold tabular-nums text-rose-200 sm:text-base">
            {formatZoneCount(nsfwCount, isLoading)} 张
          </span>
        </div>
      </Button>

      <div
        className={cn(
          'relative hidden flex-col justify-between gap-2.5 overflow-hidden rounded-2xl border p-4 transition-colors duration-200 lg:flex',
          'bg-[radial-gradient(125%_120%_at_100%_0%,rgba(250,250,250,0.08),rgba(18,18,22,0.94)_56%,rgba(12,12,16,0.98)_100%)]',
          allSelected ? 'border-white/[0.18]' : 'border-white/[0.08]',
        )}
      >
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-2">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-white/[0.14] bg-white/[0.06] text-[var(--naro-text)]">
              <Compass className="h-3.5 w-3.5" aria-hidden="true" />
            </span>
            <span className="text-base font-semibold tracking-tight text-[var(--naro-text)]">全部分区 · 创作工坊</span>
          </span>
          {!allSelected ? (
            <Button
              variant="subtle"
              size="sm"
              onClick={() => onSelectZone(null)}
              className="h-6 rounded-full border border-white/[0.12] bg-white/[0.04] px-2 text-[11px]"
            >
              查看全部
            </Button>
          ) : (
            <span className="rounded-full border border-white/[0.14] bg-white/[0.06] px-2 py-0.5 text-[10px] font-medium text-[var(--naro-text-secondary)]">
              全站视野
            </span>
          )}
        </div>

        <div className="flex items-center justify-between gap-3">
          <p className="m-0 min-w-0 text-xs leading-snug text-[var(--naro-text-secondary)]">
            全站公开{' '}
            <strong className="font-semibold tabular-nums text-[var(--naro-text)]">
              {formatZoneCount(totalCount, isLoading)} 张
            </strong>{' '}
            · 探索单轨世界书与分支剧场
          </p>
          <Button variant="primary" size="sm" onClick={onCreateCharacter} className="h-8 shrink-0 rounded-full px-3">
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            <span>创作角色</span>
          </Button>
        </div>
      </div>
    </section>
  )
}
