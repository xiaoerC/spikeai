import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowDown, ArrowUp, Layers, Package, Save, ShoppingBag, Sparkles } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton } from '@/components/primitives/Card'
import { MOD_CATEGORY_LABELS, ModMarketSubView } from '@/features/chat-workbench/ecosystem/ModMarketSubView'
import { activateMod, fetchActiveModMatrix, reorderActiveMods } from '@/services/ecosystemApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'

export interface ModMatrixTabProps {
  /** 可选当前对话会话 ID，用于提示矩阵对本会话的联动生效状态。 */
  sessionId?: string
}

type ModSubView = 'active' | 'market'

const MOD_ANCHOR_LABELS: Record<string, string> = {
  system_head: '系统头',
  before_char: '角色前',
  after_char: '角色后',
  post_history: '历史后',
  output_style: '输出文风',
}

/**
 * 右侧 Inspector「Mod 广场与激活优先级矩阵」生态面板。
 * 提供「已激活矩阵」升序重排与多锚点补丁统计摘要，以及「Mod 广场」分类检索与付费解锁子视图。
 */
export function ModMatrixTab({ sessionId }: ModMatrixTabProps) {
  const queryClient = useQueryClient()
  const [subView, setSubView] = useState<ModSubView>('active')
  const [draftItems, setDraftItems] = useState<ApiSchema<'UserActiveModItemData'>[]>([])
  const [isOrderDirty, setIsOrderDirty] = useState(false)
  const [togglingModId, setTogglingModId] = useState<string | null>(null)

  const activeMatrixQuery = useQuery({
    queryKey: queryKeys.activeMods(),
    queryFn: ({ signal }) => fetchActiveModMatrix(signal),
  })

  useEffect(() => {
    const serverItems = [...(activeMatrixQuery.data?.items ?? [])].sort((a, b) => a.priority_order - b.priority_order)
    setDraftItems(serverItems)
    setIsOrderDirty(false)
  }, [activeMatrixQuery.data])

  const reorderMutation = useMutation({
    mutationFn: (items: ApiSchema<'ModReorderItem'>[]) => reorderActiveMods({ items }),
    onSuccess: async (updated) => {
      queryClient.setQueryData(queryKeys.activeMods(), updated)
      await queryClient.invalidateQueries({ queryKey: queryKeys.mods() })
      setIsOrderDirty(false)
      toast.success('已保存 Mod 执行优先级矩阵')
    },
    onError: (err) => toast.error(extractErrorMessage(err, '保存优先级失败')),
  })

  const handleToggleModActive = async (modId: string, nextActive: boolean, priorityOrder?: number) => {
    setTogglingModId(modId)
    try {
      await activateMod(modId, {
        is_active: nextActive,
        priority_order: priorityOrder ?? null,
      })
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.activeMods() }),
        queryClient.invalidateQueries({ queryKey: queryKeys.mods() }),
      ])
      toast.success(nextActive ? '已启用该 Mod' : '已停用该 Mod')
    } catch (err) {
      toast.error(extractErrorMessage(err, '更新 Mod 启用状态失败'))
    } finally {
      setTogglingModId(null)
    }
  }

  const handleMoveItem = (index: number, direction: -1 | 1) => {
    const targetIndex = index + direction
    if (targetIndex < 0 || targetIndex >= draftItems.length) return
    setDraftItems((prev) => {
      const next = [...prev]
      const current = next[index]
      const swapped = next[targetIndex]
      if (!current || !swapped) return prev
      next[index] = swapped
      next[targetIndex] = current
      return next
    })
    setIsOrderDirty(true)
  }

  const handleSavePriority = () => {
    if (draftItems.length === 0) return
    const payloadItems: ApiSchema<'ModReorderItem'>[] = draftItems.map((item, idx) => ({
      mod_id: item.mod_id,
      priority_order: (idx + 1) * 10,
      is_active: item.is_active,
    }))
    reorderMutation.mutate(payloadItems)
  }

  const patchSummary = activeMatrixQuery.data?.patch_summary
  const anchorEntries = useMemo(
    () =>
      Object.entries(patchSummary?.patches_by_anchor ?? {}).filter(
        ([, list]) => Array.isArray(list) && list.length > 0,
      ),
    [patchSummary],
  )
  const totalPatchCount = useMemo(() => anchorEntries.reduce((sum, [, list]) => sum + list.length, 0), [anchorEntries])

  return (
    <div className="flex flex-col gap-4" data-session-id={sessionId ?? ''}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5" role="tablist" aria-label="Mod 视图切换">
          <Button
            role="tab"
            aria-selected={subView === 'active'}
            variant={subView === 'active' ? 'primary' : 'ghost'}
            size="sm"
            onClick={() => setSubView('active')}
          >
            <Layers className="h-3.5 w-3.5" aria-hidden="true" />
            已激活矩阵 ({draftItems.length})
          </Button>
          <Button
            role="tab"
            aria-selected={subView === 'market'}
            variant={subView === 'market' ? 'primary' : 'ghost'}
            size="sm"
            onClick={() => setSubView('market')}
          >
            <ShoppingBag className="h-3.5 w-3.5" aria-hidden="true" />
            Mod 广场
          </Button>
        </div>
      </div>

      {sessionId ? (
        <div className="flex items-center gap-2 rounded-xl border border-white/[0.08] bg-white/[0.02] px-3 py-2 text-xs text-[var(--naro-text-muted)]">
          <Sparkles className="h-3.5 w-3.5 shrink-0 text-[var(--naro-amber-bright)]" aria-hidden="true" />
          <span>已启用 Mod 将按升序优先级自动装配至当前会话叙事管线。</span>
        </div>
      ) : null}

      {subView === 'active' ? (
        <div className="flex flex-col gap-3">
          {activeMatrixQuery.isLoading ? (
            <div className="flex flex-col gap-2.5">
              <Skeleton className="h-20 w-full" />
              <Skeleton className="h-20 w-full" />
            </div>
          ) : draftItems.length === 0 ? (
            <EmptyState
              icon={<Package className="h-5 w-5" aria-hidden="true" />}
              title="尚未装配任何叙事 Mod"
              description="前往 Mod 广场探索玩法、文风与状态机扩展，启用后可在此编排执行优先级。"
              action={
                <Button variant="amber" size="sm" onClick={() => setSubView('market')}>
                  浏览 Mod 广场
                </Button>
              }
              className="py-8"
            />
          ) : (
            <>
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs text-[var(--naro-text-muted)]">数值越小越先执行（升序装配）</span>
                <Button
                  variant="primary"
                  size="sm"
                  disabled={!isOrderDirty}
                  loading={reorderMutation.isPending}
                  onClick={handleSavePriority}
                >
                  <Save className="h-3.5 w-3.5" aria-hidden="true" />
                  保存优先级
                </Button>
              </div>

              <div className="flex flex-col gap-2">
                {draftItems.map((item, idx) => (
                  <div
                    key={item.mod_id}
                    className={cn(
                      'rounded-2xl border p-3 transition-colors',
                      item.is_active
                        ? 'border-amber-400/25 bg-[#14141a]'
                        : 'border-white/[0.08] bg-[#101014] opacity-70',
                    )}
                  >
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge tone={item.is_active ? 'amber' : 'outline'} className="tabular-nums">
                        #{idx + 1}
                      </Badge>
                      <span className="truncate text-sm font-semibold text-[var(--naro-text)]">{item.mod_name}</span>
                      <Badge tone="neutral">{MOD_CATEGORY_LABELS[item.mod_category]}</Badge>
                      {item.mod_status === 'banned' ? <Badge tone="danger">已下架</Badge> : null}
                    </div>
                    {item.mod_summary ? (
                      <p className="mt-1 mb-0 line-clamp-2 text-xs text-[var(--naro-text-muted)]">{item.mod_summary}</p>
                    ) : null}

                    <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-2">
                      <div className="flex items-center gap-1">
                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={idx === 0}
                          aria-label={`上移 ${item.mod_name}`}
                          onClick={() => handleMoveItem(idx, -1)}
                        >
                          <ArrowUp className="h-3.5 w-3.5" aria-hidden="true" />
                          上移
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={idx === draftItems.length - 1}
                          aria-label={`下移 ${item.mod_name}`}
                          onClick={() => handleMoveItem(idx, 1)}
                        >
                          <ArrowDown className="h-3.5 w-3.5" aria-hidden="true" />
                          下移
                        </Button>
                      </div>

                      <Button
                        variant={item.is_active ? 'subtle' : 'amber'}
                        size="sm"
                        loading={togglingModId === item.mod_id}
                        onClick={() => {
                          void handleToggleModActive(item.mod_id, !item.is_active, item.priority_order)
                        }}
                      >
                        {item.is_active ? '停用' : '启用'}
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}

          {patchSummary ? (
            <section
              aria-label="多锚点补丁生效摘要"
              className="flex flex-col gap-2.5 rounded-2xl border border-white/[0.08] bg-[#0e0e12] p-3.5"
            >
              <div className="flex items-center justify-between gap-2">
                <h4 className="m-0 text-xs font-semibold text-[var(--naro-text)]">聚合生效摘要</h4>
                <span className="text-[11px] tabular-nums text-[var(--naro-amber-bright)]">
                  生效 {patchSummary.active_mod_ids?.length ?? 0} 个 Mod
                </span>
              </div>

              <div className="grid grid-cols-3 gap-2 text-center">
                <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-2">
                  <div className="text-sm font-semibold tabular-nums text-[var(--naro-text)]">{totalPatchCount}</div>
                  <div className="text-[11px] text-[var(--naro-text-muted)]">锚点补丁</div>
                </div>
                <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-2">
                  <div className="text-sm font-semibold tabular-nums text-[var(--naro-text)]">
                    {patchSummary.regex_rules?.length ?? 0}
                  </div>
                  <div className="text-[11px] text-[var(--naro-text-muted)]">安全正则</div>
                </div>
                <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-2">
                  <div className="text-sm font-semibold tabular-nums text-[var(--naro-text)]">
                    {Object.keys(patchSummary.default_variables ?? {}).length}
                  </div>
                  <div className="text-[11px] text-[var(--naro-text-muted)]">默认变量</div>
                </div>
              </div>

              {anchorEntries.length > 0 ? (
                <div className="flex flex-wrap gap-1.5">
                  {anchorEntries.map(([anchor, patches]) => (
                    <Badge key={anchor} tone="outline" className="tabular-nums">
                      {MOD_ANCHOR_LABELS[anchor] ?? anchor} · {patches.length} 条
                    </Badge>
                  ))}
                </div>
              ) : (
                <p className="m-0 text-xs text-[var(--naro-text-muted)]">当前无生效锚点提示词补丁。</p>
              )}
            </section>
          ) : null}
        </div>
      ) : (
        <ModMarketSubView
          togglingModId={togglingModId}
          onToggleModActive={(modId, nextActive) => handleToggleModActive(modId, nextActive)}
        />
      )}
    </div>
  )
}
