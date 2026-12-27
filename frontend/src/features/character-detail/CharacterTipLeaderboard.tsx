import { useQuery } from '@tanstack/react-query'
import { Coins, Crown, RefreshCw, Trophy } from 'lucide-react'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton, SurfaceCard } from '@/components/primitives/Card'
import { fetchCharacterTipLeaderboard } from '@/services/characterApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { cn } from '@/utils/cn'
import { formatCompactNumber } from '@/utils/sanitize'

const RANK_BADGE_STYLES: readonly string[] = [
  'border-amber-400/50 bg-amber-400/20 text-amber-300',
  'border-zinc-300/40 bg-zinc-300/15 text-zinc-200',
  'border-orange-400/45 bg-orange-500/15 text-orange-300',
]

export interface CharacterTipLeaderboardProps {
  characterId: string
  limit?: number
}

/**
 * 角色卡真实资金流水打赏排行榜组件。
 * 展示累计获赏汇总徽标与按累计打赏额降序排列的支持者榜单（前三名金/银/铜徽标）。
 */
export function CharacterTipLeaderboard({ characterId, limit = 10 }: CharacterTipLeaderboardProps) {
  const leaderboardQuery = useQuery({
    queryKey: queryKeys.characterTips(characterId),
    queryFn: ({ signal }) => fetchCharacterTipLeaderboard(characterId, limit, signal),
    enabled: Boolean(characterId),
  })

  const data = leaderboardQuery.data
  const items = data?.items ?? []
  const totalCoins = data?.total_coins ?? 0
  const totalTipCount = data?.total_tip_count ?? 0
  const uniqueSupporters = data?.unique_supporters ?? 0

  return (
    <SurfaceCard className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Trophy className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
          <h2 className="m-0 text-base font-semibold text-[var(--naro-text)]">打赏榜</h2>
        </div>

        <Badge tone="amber" className="tabular-nums">
          <Coins className="h-3 w-3" aria-hidden="true" />
          累计 {formatCompactNumber(totalCoins)} 币 · {totalTipCount} 笔 · {uniqueSupporters} 位支持者
        </Badge>
      </div>

      {leaderboardQuery.isPending ? (
        <div className="flex flex-col gap-2.5">
          <Skeleton className="h-14 w-full" />
          <Skeleton className="h-14 w-full" />
          <Skeleton className="h-14 w-full" />
        </div>
      ) : leaderboardQuery.isError ? (
        <div className="flex flex-col items-start gap-2.5 rounded-xl border border-red-400/25 bg-[var(--naro-danger-soft)] p-4">
          <p className="m-0 text-xs text-red-200">{extractErrorMessage(leaderboardQuery.error, '打赏榜加载失败')}</p>
          <Button variant="ghost" size="sm" onClick={() => void leaderboardQuery.refetch()}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            重新加载
          </Button>
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          icon={<Trophy className="h-5 w-5" aria-hidden="true" />}
          title="暂无打赏记录"
          description="成为第一位打赏支持的玩家"
          className="py-8"
        />
      ) : (
        <ol className="m-0 flex list-none flex-col gap-2 p-0">
          {items.map((item, idx) => {
            const rank = idx + 1
            const topStyle = RANK_BADGE_STYLES[idx]
            const isTopThree = idx < 3

            return (
              <li
                key={item.user_id}
                className={cn(
                  'flex items-center justify-between gap-3 rounded-xl border border-white/[0.07] bg-white/[0.02] px-3.5 py-2.5',
                  rank === 1 && 'border-amber-400/25 bg-amber-400/[0.05]',
                )}
              >
                <div className="flex min-w-0 items-center gap-3">
                  <span
                    className={cn(
                      'inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border text-xs font-semibold tabular-nums',
                      topStyle ?? 'border-white/[0.1] bg-white/[0.04] text-[var(--naro-text-muted)]',
                    )}
                  >
                    {rank === 1 ? (
                      <>
                        <Crown className="h-3.5 w-3.5" aria-hidden="true" />
                        <span className="sr-only">第 1 名</span>
                      </>
                    ) : (
                      rank
                    )}
                  </span>

                  {item.avatar_url ? (
                    <img
                      src={item.avatar_url}
                      alt={item.username}
                      className="h-8 w-8 shrink-0 rounded-full border border-white/[0.12] object-cover"
                    />
                  ) : (
                    <div
                      className={cn(
                        'flex h-8 w-8 shrink-0 items-center justify-center rounded-full border text-xs font-semibold',
                        isTopThree
                          ? 'border-amber-400/30 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]'
                          : 'border-white/[0.1] bg-white/[0.05] text-[var(--naro-text-secondary)]',
                      )}
                    >
                      {item.username.slice(0, 1).toUpperCase()}
                    </div>
                  )}

                  <div className="flex min-w-0 flex-col gap-0.5">
                    <div className="flex min-w-0 items-center gap-1.5">
                      <span className="truncate text-sm font-medium text-[var(--naro-text)]">{item.username}</span>
                      <Badge tone="neutral" className="tabular-nums">
                        Lv.{item.player_level ?? 1}
                      </Badge>
                    </div>
                    <span className="text-[11px] tabular-nums text-[var(--naro-text-muted)]">
                      累计打赏 {item.tip_count} 笔
                    </span>
                  </div>
                </div>

                <span className="inline-flex shrink-0 items-center gap-1 text-sm font-semibold tabular-nums text-[var(--naro-amber-bright)]">
                  <Coins className="h-3.5 w-3.5" aria-hidden="true" />
                  {formatCompactNumber(item.total_amount)} 币
                </span>
              </li>
            )
          })}
        </ol>
      )}
    </SurfaceCard>
  )
}
