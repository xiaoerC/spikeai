import { CalendarCheck, Check, CheckCircle2, Coins, Gem, Gift } from 'lucide-react'
import type { ReactNode } from 'react'
import { Button } from '@/components/primitives/Button'
import { Badge, SurfaceCard } from '@/components/primitives/Card'
import { cn } from '@/utils/cn'

const STREAK_CYCLE_DAYS = [1, 2, 3, 4, 5, 6, 7] as const

function calcStreakCompletedInCycle(consecutiveDays: number, checkedInToday: boolean): number {
  if (consecutiveDays <= 0) return 0
  return checkedInToday ? ((consecutiveDays - 1) % 7) + 1 : consecutiveDays % 7
}

function CurrencyBalanceCard({
  label,
  badge,
  amount,
  caption,
  icon,
  highlighted,
}: {
  label: string
  badge: string
  amount: number
  caption: string
  icon: ReactNode
  highlighted?: boolean
}) {
  return (
    <div
      className={cn(
        'flex flex-col gap-2 rounded-2xl border p-4',
        highlighted ? 'border-amber-400/25 bg-amber-500/[0.06]' : 'border-white/[0.1] bg-white/[0.03]',
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <span
          className={cn(
            'inline-flex items-center gap-1.5 text-xs font-medium',
            highlighted ? 'text-[var(--naro-amber-bright)]' : 'text-[var(--naro-text-secondary)]',
          )}
        >
          {icon}
          {label}
        </span>
        <Badge tone={highlighted ? 'amber' : 'neutral'}>{badge}</Badge>
      </div>
      <div
        className={cn(
          'text-3xl font-semibold tracking-tight tabular-nums',
          highlighted ? 'text-[var(--naro-amber-bright)]' : 'text-[var(--naro-text)]',
        )}
      >
        {amount.toLocaleString('zh-CN')}
      </div>
      <p className="m-0 text-[11px] text-[var(--naro-text-muted)]">{caption}</p>
    </div>
  )
}

export interface WalletCheckinCardProps {
  starCoins: number
  moonGems: number
  checkedInToday: boolean
  consecutiveDays: number
  checkingIn: boolean
  onCheckin: () => void
  className?: string
}

/**
 * CSO 双币余额与 7 天周期每日签到卡片：
 * 展示实时星元与月华余额、连续签到周期高亮进度以及幂等签到操作按钮。
 */
export function WalletCheckinCard({
  starCoins,
  moonGems,
  checkedInToday,
  consecutiveDays,
  checkingIn,
  onCheckin,
  className,
}: WalletCheckinCardProps) {
  const completedInCycle = calcStreakCompletedInCycle(consecutiveDays, checkedInToday)

  return (
    <SurfaceCard className={cn('flex flex-col justify-between gap-5', className)}>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <CurrencyBalanceCard
          label="星元余额"
          badge="Star Coins"
          amount={starCoins}
          caption="用于角色叙事对话、创作者打赏与日常消费"
          icon={<Coins className="h-4 w-4" aria-hidden="true" />}
          highlighted
        />
        <CurrencyBalanceCard
          label="月华余额"
          badge="Moon Gems"
          amount={moonGems}
          caption="高阶叙事权益与创作者精品模组专属资产"
          icon={<Gem className="h-4 w-4 text-zinc-200" aria-hidden="true" />}
        />
      </div>

      <div className="flex flex-col gap-3.5 rounded-2xl border border-white/[0.08] bg-white/[0.02] p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-col gap-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-semibold text-[var(--naro-text)]">每日签到 · 7 天周期礼遇</span>
              <Badge tone="amber" className="tabular-nums">
                已连续 {consecutiveDays} 天
              </Badge>
            </div>
            <p className="m-0 text-xs text-[var(--naro-text-muted)]">
              每日签到立得 50 星元与 20 经验，连续满 7 天额外加赠 50 星元（单日共 100 星元）。
            </p>
          </div>

          <Button
            variant={checkedInToday ? 'ghost' : 'amber'}
            size="md"
            disabled={checkedInToday || checkingIn}
            loading={checkingIn}
            onClick={onCheckin}
          >
            {checkedInToday ? (
              <>
                <CheckCircle2 className="h-4 w-4 text-[var(--naro-success)]" aria-hidden="true" />
                今日已签到
              </>
            ) : (
              <>
                <CalendarCheck className="h-4 w-4" aria-hidden="true" />
                每日签到
              </>
            )}
          </Button>
        </div>

        <div className="grid grid-cols-7 gap-1.5">
          {STREAK_CYCLE_DAYS.map((day) => {
            const isDone = day <= completedInCycle
            const isNext = !checkedInToday && day === completedInCycle + 1
            return (
              <div
                key={day}
                className={cn(
                  'flex flex-col items-center justify-center gap-1 rounded-xl border px-1 py-2 text-center tabular-nums',
                  isDone && 'border-amber-400/35 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
                  isNext && 'border-dashed border-amber-400/50 bg-amber-500/[0.05] text-[var(--naro-text)]',
                  !isDone && !isNext && 'border-white/[0.06] bg-white/[0.02] text-[var(--naro-text-muted)]',
                )}
              >
                <span className="text-[11px] font-medium">第{day}天</span>
                {isDone ? (
                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                ) : day === 7 ? (
                  <Gift className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                ) : (
                  <span className="text-[11px] font-semibold">+50</span>
                )}
              </div>
            )
          })}
        </div>
      </div>
    </SurfaceCard>
  )
}
