import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Search, ShoppingBag } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton } from '@/components/primitives/Card'
import { ConfirmDialog } from '@/components/primitives/ConfirmDialog'
import { Input } from '@/components/primitives/Input'
import { fetchMods, purchaseMod } from '@/services/ecosystemApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { createIdempotencyKey } from '@/utils/idempotency'

type ModCategoryFilter = 'all' | ApiSchema<'ModItemData'>['category']

const MOD_CATEGORY_OPTIONS: ReadonlyArray<{ value: ModCategoryFilter; label: string }> = [
  { value: 'all', label: '全部' },
  { value: 'gameplay', label: '玩法' },
  { value: 'writing', label: '文风' },
  { value: 'state_engine', label: '状态机' },
  { value: 'world', label: '世界观' },
  { value: 'ui', label: '界面' },
]

/** Mod 分类中文显示映射。 */
export const MOD_CATEGORY_LABELS: Record<ApiSchema<'ModItemData'>['category'], string> = {
  gameplay: '玩法',
  writing: '文风',
  state_engine: '状态机',
  world: '世界观',
  ui: '界面',
}

function formatCurrencyLabel(currency: 'star' | 'moon'): string {
  return currency === 'moon' ? '月华' : '星元'
}

export interface ModMarketSubViewProps {
  /** 当前正在切换启停态的 Mod ID。 */
  togglingModId: string | null
  /** 切换免费或已购 Mod 启停状态回调。 */
  onToggleModActive: (modId: string, nextActive: boolean) => Promise<void>
}

/**
 * Mod 广场检索、付费解锁与快捷启停子视图。
 * 付费 Mod 购买前强制经 `ConfirmDialog` 二次确认，并携带幂等键完成结算与钱包缓存同步。
 */
export function ModMarketSubView({ togglingModId, onToggleModActive }: ModMarketSubViewProps) {
  const queryClient = useQueryClient()
  const [selectedCategory, setSelectedCategory] = useState<ModCategoryFilter>('all')
  const [searchKeyword, setSearchKeyword] = useState('')
  const [purchaseTarget, setPurchaseTarget] = useState<ApiSchema<'ModItemData'> | null>(null)

  const normalizedKeyword = searchKeyword.trim()
  const marketQuery = useQuery({
    queryKey: queryKeys.mods({ category: selectedCategory, keyword: normalizedKeyword }),
    queryFn: ({ signal }) =>
      fetchMods(
        {
          category: selectedCategory === 'all' ? undefined : selectedCategory,
          keyword: normalizedKeyword || undefined,
          page: 1,
          page_size: 30,
        },
        signal,
      ),
  })

  const purchaseMutation = useMutation({
    mutationFn: (mod: ApiSchema<'ModItemData'>) => purchaseMod(mod.id, createIdempotencyKey('mod-buy')),
    onSuccess: async (res, mod) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.wallet() }),
        queryClient.invalidateQueries({ queryKey: queryKeys.walletTransactions() }),
        queryClient.invalidateQueries({ queryKey: queryKeys.mods() }),
        queryClient.invalidateQueries({ queryKey: queryKeys.activeMods() }),
      ])
      setPurchaseTarget(null)
      const unit = formatCurrencyLabel(res.currency)
      toast.success(
        res.already_owned
          ? `已拥有「${mod.name}」，可直接启用`
          : `已解锁「${mod.name}」，剩余 ${res.buyer_balance_after.toLocaleString()} ${unit}`,
      )
    },
    onError: (err) => toast.error(extractErrorMessage(err, '购买解锁失败，请检查余额后重试')),
  })

  const items = marketQuery.data?.items ?? []

  return (
    <div className="flex flex-col gap-3">
      <div className="relative">
        <Search
          className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[var(--naro-text-muted)]"
          aria-hidden="true"
        />
        <Input
          aria-label="搜索 Mod 广场"
          value={searchKeyword}
          placeholder="搜索 Mod 名称、玩法或文风关键词…"
          className="pl-9"
          onChange={(e) => setSearchKeyword(e.target.value)}
        />
      </div>

      <div className="flex flex-wrap gap-1.5" role="group" aria-label="按分类筛选 Mod">
        {MOD_CATEGORY_OPTIONS.map((opt) => (
          <Button
            key={opt.value}
            variant={selectedCategory === opt.value ? 'amber' : 'ghost'}
            size="sm"
            onClick={() => setSelectedCategory(opt.value)}
          >
            {opt.label}
          </Button>
        ))}
      </div>

      {marketQuery.isLoading ? (
        <div className="flex flex-col gap-2.5">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          icon={<ShoppingBag className="h-5 w-5" aria-hidden="true" />}
          title="未找到匹配的 Mod"
          description="尝试切换分类标签或缩短搜索关键词。"
          className="py-8"
        />
      ) : (
        <div className="flex flex-col gap-2.5">
          {items.map((mod) => {
            const isPaid = mod.price_amount > 0
            const needsPurchase = isPaid && !mod.is_purchased
            const unit = formatCurrencyLabel(mod.price_currency)

            return (
              <div
                key={mod.id}
                className="flex flex-col gap-2.5 rounded-2xl border border-white/[0.08] bg-[#121216] p-3.5"
              >
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="truncate text-sm font-semibold text-[var(--naro-text)]">{mod.name}</span>
                  <Badge tone="neutral">{MOD_CATEGORY_LABELS[mod.category]}</Badge>
                  {isPaid ? (
                    <Badge tone="amber" className="tabular-nums">
                      {mod.price_amount} {unit}
                    </Badge>
                  ) : (
                    <Badge tone="success">免费</Badge>
                  )}
                  {isPaid && mod.is_purchased ? <Badge tone="outline">已购</Badge> : null}
                </div>

                {mod.summary ? (
                  <p className="m-0 line-clamp-2 text-xs text-[var(--naro-text-secondary)]">{mod.summary}</p>
                ) : null}

                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-2">
                  <span className="text-[11px] tabular-nums text-[var(--naro-text-muted)]">
                    v{mod.version} · {mod.install_count} 装配 · {mod.prompt_patch_count ?? 0} 补丁
                  </span>

                  {needsPurchase ? (
                    <Button variant="amber" size="sm" onClick={() => setPurchaseTarget(mod)}>
                      购买解锁
                    </Button>
                  ) : (
                    <Button
                      variant={mod.is_active ? 'ghost' : 'primary'}
                      size="sm"
                      loading={togglingModId === mod.id}
                      onClick={() => {
                        void onToggleModActive(mod.id, !mod.is_active)
                      }}
                    >
                      {mod.is_active ? '停用' : '启用'}
                    </Button>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      )}

      <ConfirmDialog
        open={Boolean(purchaseTarget)}
        onOpenChange={(open) => {
          if (!open) setPurchaseTarget(null)
        }}
        title="确认购买解锁 Mod"
        description={
          purchaseTarget
            ? `确认支付 ${purchaseTarget.price_amount} ${formatCurrencyLabel(purchaseTarget.price_currency)} 解锁「${purchaseTarget.name}」吗？本次扣款受幂等键保护，成功后即可在矩阵中启用。`
            : ''
        }
        confirmLabel="确认购买"
        loading={purchaseMutation.isPending}
        onConfirm={() => {
          if (!purchaseTarget) return
          purchaseMutation.mutate(purchaseTarget)
        }}
      />
    </div>
  )
}
