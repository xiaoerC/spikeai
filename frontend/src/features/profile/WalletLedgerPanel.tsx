import { useQuery } from '@tanstack/react-query'
import { ArrowDownLeft, ArrowUpRight, ChevronLeft, ChevronRight, ReceiptText, RefreshCw } from 'lucide-react'
import { useState } from 'react'
import { Button } from '@/components/primitives/Button'
import { Badge, type BadgeTone, EmptyState, Skeleton, SurfaceCard } from '@/components/primitives/Card'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { fetchWalletTransactions, type WalletTransactionsQuery } from '@/services/userWalletApi'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'
import { formatDateTime } from '@/utils/sanitize'

type CurrencyFilter = 'all' | 'star' | 'moon'

const PAGE_SIZE = 10

const CURRENCY_TABS: ReadonlyArray<{ id: CurrencyFilter; label: string }> = [
  { id: 'all', label: '全部' },
  { id: 'star', label: '星元' },
  { id: 'moon', label: '月华' },
]

const TX_TYPE_META: Record<string, { label: string; tone: BadgeTone }> = {
  register_bonus: { label: '注册赠礼', tone: 'success' },
  daily_checkin: { label: '每日签到', tone: 'amber' },
  invite_reward: { label: '邀请奖励', tone: 'amber' },
  chat_freeze: { label: '对话消耗', tone: 'neutral' },
  chat_refund: { label: '对话退差', tone: 'success' },
  tip_send: { label: '角色打赏', tone: 'danger' },
  tip_receive: { label: '打赏收入', tone: 'success' },
  mod_purchase: { label: '模组购买', tone: 'neutral' },
  mod_sale: { label: '模组分成', tone: 'success' },
  admin_adjust: { label: '平台调账', tone: 'outline' },
  admin_refund: { label: '平台退款', tone: 'success' },
}

function getTxTypeMeta(txType: string): { label: string; tone: BadgeTone } {
  return TX_TYPE_META[txType] ?? { label: txType, tone: 'outline' }
}

function formatCurrencyLabel(currency: ApiSchema<'WalletTransactionData'>['currency']): string {
  return currency === 'moon' ? '月华' : '星元'
}

export interface WalletLedgerPanelProps {
  enabled?: boolean
  className?: string
}

/**
 * CSO 不可变资金流水账本面板：
 * 支持按币种（全部 / 星元 / 月华）筛选与分页浏览，完整呈现类型标签、金额正负变动、变动后余额快照与入账时间。
 */
export function WalletLedgerPanel({ enabled = true, className }: WalletLedgerPanelProps) {
  const [currencyFilter, setCurrencyFilter] = useState<CurrencyFilter>('all')
  const [page, setPage] = useState(1)

  const queryParams: WalletTransactionsQuery = {
    page,
    page_size: PAGE_SIZE,
    ...(currencyFilter !== 'all' ? { currency: currencyFilter } : {}),
  }

  const txQuery = useQuery({
    queryKey: queryKeys.walletTransactions(queryParams as Record<string, unknown>),
    queryFn: ({ signal }) => fetchWalletTransactions(queryParams, signal),
    enabled,
  })

  const handleChangeCurrency = (nextFilter: CurrencyFilter) => {
    setCurrencyFilter(nextFilter)
    setPage(1)
  }

  const items = txQuery.data?.items ?? []
  const total = txQuery.data?.total ?? 0
  const currentPage = txQuery.data?.page ?? page
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const hasMore = txQuery.data?.has_more ?? currentPage < totalPages

  return (
    <SurfaceCard className={cn('flex flex-col gap-4', className)}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <div className="flex items-center gap-2">
            <ReceiptText className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
            <h2 className="m-0 text-base font-semibold text-[var(--naro-text)]">不可变资金流水账本</h2>
          </div>
          <p className="m-0 text-xs text-[var(--naro-text-muted)]">
            每笔星元与月华变动均按行锁事务只追加落账，支持余额快照溯源。
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div
            role="group"
            aria-label="按币种筛选流水"
            className="inline-flex items-center gap-1 rounded-xl border border-white/[0.08] bg-white/[0.03] p-1"
          >
            {CURRENCY_TABS.map((tab) => {
              const active = currencyFilter === tab.id
              return (
                <Button
                  key={tab.id}
                  variant="subtle"
                  size="sm"
                  aria-pressed={active}
                  onClick={() => handleChangeCurrency(tab.id)}
                  className={cn(
                    'h-7 rounded-lg px-2.5 text-xs',
                    active && 'bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
                  )}
                >
                  {tab.label}
                </Button>
              )
            })}
          </div>

          <Button
            variant="ghost"
            size="icon"
            aria-label="刷新资金流水"
            loading={txQuery.isFetching && !txQuery.isPending}
            onClick={() => {
              void txQuery.refetch()
            }}
            className="h-9 w-9"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
        </div>
      </div>

      {txQuery.isPending ? (
        <div className="flex flex-col gap-2.5" aria-busy="true">
          <Skeleton className="h-14 w-full" />
          <Skeleton className="h-14 w-full" />
          <Skeleton className="h-14 w-full" />
          <Skeleton className="h-14 w-full" />
        </div>
      ) : txQuery.isError ? (
        <div className="flex flex-col items-start gap-3 rounded-xl border border-red-400/25 bg-[var(--naro-danger-soft)] p-4">
          <p className="m-0 text-xs text-red-200">{extractErrorMessage(txQuery.error, '资金流水加载失败')}</p>
          <Button variant="ghost" size="sm" onClick={() => void txQuery.refetch()}>
            重新加载
          </Button>
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          icon={<ReceiptText className="h-5 w-5" aria-hidden="true" />}
          title="暂无符合条件的资金流水"
          description={
            currencyFilter === 'all'
              ? '完成每日签到、好友邀请或参与角色叙事后，变动明细将实时记录于此。'
              : `当前尚未产生${currencyFilter === 'star' ? '星元' : '月华'}账本流水。`
          }
          className="py-10"
        />
      ) : (
        <ul className="m-0 flex list-none flex-col gap-2 p-0">
          {items.map((tx) => {
            const isIncome = tx.amount > 0
            const typeMeta = getTxTypeMeta(tx.tx_type)
            const unitLabel = formatCurrencyLabel(tx.currency)
            const signedAmount = `${isIncome ? '+' : '-'}${Math.abs(tx.amount).toLocaleString('zh-CN')}`

            return (
              <li
                key={tx.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/[0.06] bg-white/[0.02] px-3.5 py-3 transition-colors hover:border-white/[0.12] hover:bg-white/[0.04]"
              >
                <div className="flex min-w-0 flex-1 items-center gap-3">
                  <div
                    className={cn(
                      'flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border',
                      isIncome
                        ? 'border-emerald-400/25 bg-[var(--naro-success-soft)] text-[var(--naro-success)]'
                        : 'border-red-400/25 bg-[var(--naro-danger-soft)] text-[var(--naro-danger)]',
                    )}
                  >
                    {isIncome ? (
                      <ArrowDownLeft className="h-4 w-4" aria-hidden="true" />
                    ) : (
                      <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
                    )}
                  </div>

                  <div className="flex min-w-0 flex-1 flex-col gap-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge tone={typeMeta.tone}>{typeMeta.label}</Badge>
                      <Badge tone={tx.currency === 'star' ? 'amber' : 'neutral'}>{unitLabel}</Badge>
                      <span className="truncate text-sm font-medium text-[var(--naro-text)]">
                        {tx.description?.trim() || typeMeta.label}
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] tabular-nums text-[var(--naro-text-muted)]">
                      <span>{formatDateTime(tx.created_at)}</span>
                      {tx.reference_type ? <span>来源：{tx.reference_type}</span> : null}
                    </div>
                  </div>
                </div>

                <div className="flex shrink-0 flex-col items-end gap-0.5 text-right tabular-nums">
                  <span
                    className={cn(
                      'text-sm font-semibold tracking-tight',
                      isIncome ? 'text-[var(--naro-success)]' : 'text-[var(--naro-danger)]',
                    )}
                  >
                    {signedAmount} {unitLabel}
                  </span>
                  <span className="text-[11px] text-[var(--naro-text-muted)]">
                    变动后余额 {tx.balance_after.toLocaleString('zh-CN')}
                  </span>
                </div>
              </li>
            )
          })}
        </ul>
      )}

      {total > 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-3 text-xs tabular-nums text-[var(--naro-text-muted)]">
          <span>
            共 {total.toLocaleString('zh-CN')} 条流水 · 第 {currentPage} / {totalPages} 页
          </span>
          <div className="flex items-center gap-1.5">
            <Button
              variant="ghost"
              size="sm"
              disabled={currentPage <= 1 || txQuery.isFetching}
              onClick={() => setPage((prev) => Math.max(1, prev - 1))}
            >
              <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
              上一页
            </Button>
            <Button
              variant="ghost"
              size="sm"
              disabled={!hasMore || currentPage >= totalPages || txQuery.isFetching}
              onClick={() => setPage((prev) => prev + 1)}
            >
              下一页
              <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Button>
          </div>
        </div>
      ) : null}
    </SurfaceCard>
  )
}
