import { useQuery } from '@tanstack/react-query'
import { Brain, Check, Coins, Cpu, RefreshCw, ShieldAlert } from 'lucide-react'
import { useMemo, useState } from 'react'
import { AdaptiveSheet } from '@/components/primitives/AdaptiveSheet'
import { Button } from '@/components/primitives/Button'
import { Badge, type BadgeTone, EmptyState, Skeleton } from '@/components/primitives/Card'
import { fetchPublicLLMModels } from '@/services/chatWorkbenchApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'

type TierFilterKey = 'all' | ApiSchema<'ModelTier'>

const TIER_FILTERS: ReadonlyArray<{ key: TierFilterKey; label: string }> = [
  { key: 'all', label: '全部' },
  { key: 'free', label: '免费' },
  { key: 'standard', label: '标准' },
  { key: 'pro', label: '进阶' },
  { key: 'reasoning', label: '推理' },
]

const TIER_BADGE_META: Record<ApiSchema<'ModelTier'>, { label: string; tone: BadgeTone }> = {
  free: { label: '免费', tone: 'success' },
  standard: { label: '标准', tone: 'neutral' },
  pro: { label: '进阶', tone: 'amber' },
  reasoning: { label: '推理', tone: 'amber' },
}

const LOAD_LEVEL_META: Record<
  NonNullable<ApiSchema<'PublicLLMModelItem'>['load_level']>,
  { label: string; dotClass: string; textClass: string }
> = {
  low: { label: '空闲', dotClass: 'bg-emerald-400', textClass: 'text-[var(--naro-success)]' },
  medium: { label: '平稳', dotClass: 'bg-amber-400', textClass: 'text-[var(--naro-amber-bright)]' },
  high: { label: '繁忙', dotClass: 'bg-red-400', textClass: 'text-[var(--naro-danger)]' },
  unknown: { label: '未知', dotClass: 'bg-zinc-500', textClass: 'text-[var(--naro-text-muted)]' },
}

function formatContextWindow(tokens: number): string {
  if (tokens >= 1_000_000) {
    return `${(tokens / 1_000_000).toFixed(tokens % 1_000_000 === 0 ? 0 : 1)}M`
  }
  if (tokens >= 1000) {
    return `${Math.round(tokens / 1000)}K`
  }
  return String(tokens)
}

function formatTtft(ttftMs?: number | null): string {
  if (ttftMs === null || ttftMs === undefined || !Number.isFinite(ttftMs)) {
    return '--'
  }
  if (ttftMs >= 1000) {
    return `${(ttftMs / 1000).toFixed(2)}s`
  }
  return `${Math.round(ttftMs)}ms`
}

function formatRatePercent(rate?: number): string {
  if (rate === undefined || !Number.isFinite(rate)) {
    return '--'
  }
  return `${(Math.max(0, Math.min(1, rate)) * 100).toFixed(1)}%`
}

function formatCurrencyLabel(currency: ApiSchema<'PublicLLMModelItem'>['currency']): string {
  return currency === 'moon' ? '月华' : '星元'
}

export interface ModelSelectorSheetProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  selectedModelId: string | null
  onSelectModel: (model: ApiSchema<'PublicLLMModelItem'>) => void
}

/**
 * 透明实时指标模型选择器浮层。
 * 完整呈现模型档位、思考链能力、单轮预冻结上限、上下文窗口与实时 TTFT/成功率/截断率/负载状态。
 */
export function ModelSelectorSheet({ open, onOpenChange, selectedModelId, onSelectModel }: ModelSelectorSheetProps) {
  const [tierFilter, setTierFilter] = useState<TierFilterKey>('all')

  const modelsQuery = useQuery({
    queryKey: queryKeys.llmModels(),
    queryFn: ({ signal }) => fetchPublicLLMModels(signal),
    enabled: open,
  })

  const sortedModels = useMemo(() => {
    const items = modelsQuery.data?.items ?? []
    return [...items].sort((a, b) => {
      const orderDiff = (a.sort_order ?? 100) - (b.sort_order ?? 100)
      return orderDiff !== 0 ? orderDiff : a.display_name.localeCompare(b.display_name)
    })
  }, [modelsQuery.data?.items])

  const tierCounts = useMemo(() => {
    const counts: Record<TierFilterKey, number> = {
      all: sortedModels.length,
      free: 0,
      standard: 0,
      pro: 0,
      reasoning: 0,
    }
    for (const model of sortedModels) {
      counts[model.tier] = (counts[model.tier] ?? 0) + 1
    }
    return counts
  }, [sortedModels])

  const visibleModels = useMemo(() => {
    if (tierFilter === 'all') return sortedModels
    return sortedModels.filter((item) => item.tier === tierFilter)
  }, [sortedModels, tierFilter])

  const handleChoose = (model: ApiSchema<'PublicLLMModelItem'>) => {
    onSelectModel(model)
    onOpenChange(false)
  }

  return (
    <AdaptiveSheet
      open={open}
      onOpenChange={onOpenChange}
      title="选择叙事模型"
      description="公开展示实时首字延迟、成功率、截断率与单轮预冻结上限"
      desktopVariant="drawer"
    >
      <div className="flex flex-col gap-4">
        <div className="flex items-center justify-between gap-2">
          <div role="group" aria-label="模型档位筛选" className="flex flex-wrap items-center gap-1.5">
            {TIER_FILTERS.map((filter) => {
              const active = tierFilter === filter.key
              return (
                <Button
                  key={filter.key}
                  variant="ghost"
                  size="sm"
                  aria-pressed={active}
                  onClick={() => setTierFilter(filter.key)}
                  className={cn(
                    'h-7 px-2.5 text-xs',
                    active && 'border-amber-400/45 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
                  )}
                >
                  <span>{filter.label}</span>
                  <span className="text-[10px] tabular-nums opacity-75">{tierCounts[filter.key]}</span>
                </Button>
              )
            })}
          </div>

          <Button
            variant="subtle"
            size="icon"
            loading={modelsQuery.isFetching}
            aria-label="刷新模型实时指标"
            onClick={() => void modelsQuery.refetch()}
            className="h-8 w-8 shrink-0"
          >
            {!modelsQuery.isFetching ? <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" /> : null}
          </Button>
        </div>

        {modelsQuery.isPending ? (
          <div className="flex flex-col gap-3">
            <Skeleton className="h-32 w-full" />
            <Skeleton className="h-32 w-full" />
            <Skeleton className="h-32 w-full" />
          </div>
        ) : modelsQuery.isError ? (
          <EmptyState
            icon={<ShieldAlert className="h-5 w-5" aria-hidden="true" />}
            title="模型目录加载失败"
            description={extractErrorMessage(modelsQuery.error, '暂时无法获取可用模型与性能指标。')}
            action={
              <Button variant="ghost" size="sm" onClick={() => void modelsQuery.refetch()}>
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                重新加载
              </Button>
            }
          />
        ) : visibleModels.length === 0 ? (
          <EmptyState
            icon={<Cpu className="h-5 w-5" aria-hidden="true" />}
            title="该档位暂无可用模型"
            description="可以切换至「全部」档位查看当前开放的全部叙事模型。"
            action={
              tierFilter !== 'all' ? (
                <Button variant="ghost" size="sm" onClick={() => setTierFilter('all')}>
                  查看全部模型
                </Button>
              ) : null
            }
            className="py-10"
          />
        ) : (
          <div className="flex flex-col gap-3">
            {visibleModels.map((model) => {
              const isSelected = model.id === selectedModelId
              const tierMeta = TIER_BADGE_META[model.tier]
              const loadMeta = LOAD_LEVEL_META[model.load_level ?? 'unknown']
              const currencyLabel = formatCurrencyLabel(model.currency)
              const costLabel = model.cost_per_turn <= 0 ? '免费' : `最高 ${model.cost_per_turn} ${currencyLabel}/轮`

              return (
                <article
                  key={model.id}
                  className={cn(
                    'flex flex-col gap-3 rounded-2xl border p-3.5 transition-colors',
                    isSelected
                      ? 'border-amber-400/50 bg-[var(--naro-amber-soft)]/40'
                      : 'border-white/[0.09] bg-white/[0.02]',
                  )}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex min-w-0 flex-col gap-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <h3 className="m-0 text-sm font-semibold text-[var(--naro-text)]">{model.display_name}</h3>
                        <Badge tone={tierMeta.tone}>{tierMeta.label}</Badge>
                        {model.supports_reasoning ? (
                          <Badge tone="amber">
                            <Brain className="h-3 w-3" aria-hidden="true" />
                            思考链
                          </Badge>
                        ) : null}
                      </div>
                      <span className="truncate font-mono text-[11px] text-[var(--naro-text-muted)]">
                        {model.model_key}
                      </span>
                    </div>

                    <Button
                      variant={isSelected ? 'amber' : 'primary'}
                      size="sm"
                      onClick={() => handleChoose(model)}
                      className="h-7 shrink-0 px-2.5 text-xs"
                    >
                      {isSelected ? (
                        <>
                          <Check className="h-3.5 w-3.5" aria-hidden="true" />
                          已选用
                        </>
                      ) : (
                        '选用'
                      )}
                    </Button>
                  </div>

                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[var(--naro-text-secondary)]">
                    <span className="inline-flex items-center gap-1 tabular-nums">
                      <Coins className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                      <span>预冻结：{costLabel}</span>
                    </span>
                    <span className="tabular-nums text-[var(--naro-text-muted)]">
                      上下文 {formatContextWindow(model.context_window)} · 输出上限{' '}
                      {formatContextWindow(model.max_output_tokens)}
                    </span>
                  </div>

                  <div className="grid grid-cols-4 gap-1.5 rounded-xl border border-white/[0.06] bg-[#0e0e13] p-2">
                    <div className="flex flex-col gap-0.5">
                      <span className="text-[10px] text-[var(--naro-text-muted)]">首字延迟</span>
                      <span className="text-xs font-semibold tabular-nums text-[var(--naro-text)]">
                        {formatTtft(model.ttft_ms)}
                      </span>
                    </div>
                    <div className="flex flex-col gap-0.5">
                      <span className="text-[10px] text-[var(--naro-text-muted)]">成功率</span>
                      <span className="text-xs font-semibold tabular-nums text-[var(--naro-success)]">
                        {formatRatePercent(model.success_rate)}
                      </span>
                    </div>
                    <div className="flex flex-col gap-0.5">
                      <span className="text-[10px] text-[var(--naro-text-muted)]">截断率</span>
                      <span className="text-xs font-semibold tabular-nums text-[var(--naro-text)]">
                        {formatRatePercent(model.truncation_rate)}
                      </span>
                    </div>
                    <div className="flex flex-col gap-0.5">
                      <span className="text-[10px] text-[var(--naro-text-muted)]">实时负载</span>
                      <span className={cn('inline-flex items-center gap-1 text-xs font-semibold', loadMeta.textClass)}>
                        <span className={cn('h-2 w-2 rounded-full', loadMeta.dotClass)} aria-hidden="true" />
                        {loadMeta.label}
                      </span>
                    </div>
                  </div>
                </article>
              )
            })}
          </div>
        )}
      </div>
    </AdaptiveSheet>
  )
}
