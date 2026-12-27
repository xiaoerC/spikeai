import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BookOpen, ChevronDown, ChevronUp, Link2, Plus, Sparkles, Unlink } from 'lucide-react'
import { type FormEvent, useMemo, useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton } from '@/components/primitives/Card'
import { FieldLabel, Input, Textarea } from '@/components/primitives/Input'
import { WorldBookDetailPanel } from '@/features/chat-workbench/ecosystem/WorldBookDetailPanel'
import { createWorldBook, fetchWorldBooks } from '@/services/ecosystemApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { useAuthStore } from '@/stores/authStore'
import { useChatRuntimeStore } from '@/stores/chatRuntimeStore'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'

export interface WorldBookInspectorTabProps {
  /** 当前对话会话 ID。 */
  sessionId: string
  /** 可选当前对话关联角色卡 ID。 */
  characterId?: string
  /** 当前会话已挂载的单轨世界书 ID 集合。 */
  mountedWorldbookIds: string[]
  /** 更新当前会话挂载世界书 ID 集合的回调。 */
  onUpdateMountedIds: (nextIds: string[]) => Promise<void>
}

/**
 * 右侧 Inspector「单轨世界书」生态面板。
 * 订阅 `useChatRuntimeStore` 展示本轮 Aho-Corasick / pgvector 实时命中世界书，提供会话挂载、新建世界书与词条维护入口。
 */
export function WorldBookInspectorTab({
  sessionId,
  characterId,
  mountedWorldbookIds,
  onUpdateMountedIds,
}: WorldBookInspectorTabProps) {
  const queryClient = useQueryClient()
  const currentUserId = useAuthStore((s) => s.user?.user_id ?? null)
  const hitWorldbookIds = useChatRuntimeStore((s) => s.hitWorldbookIds)

  const [scope, setScope] = useState<'mine' | 'public'>('mine')
  const [createBookOpen, setCreateBookOpen] = useState(false)
  const [newBookName, setNewBookName] = useState('')
  const [newBookDesc, setNewBookDesc] = useState('')
  const [newBookBudget, setNewBookBudget] = useState('2048')
  const [newBookPublic, setNewBookPublic] = useState(false)
  const [bindCharacter, setBindCharacter] = useState(Boolean(characterId))
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [mountingId, setMountingId] = useState<string | null>(null)

  const mineQuery = useQuery({
    queryKey: queryKeys.worldbooks({ scope: 'mine', page_size: 50 }),
    queryFn: ({ signal }) => fetchWorldBooks({ scope: 'mine', page_size: 50 }, signal),
  })

  const publicQuery = useQuery({
    queryKey: queryKeys.worldbooks({ scope: 'public', page_size: 50 }),
    queryFn: ({ signal }) => fetchWorldBooks({ scope: 'public', page_size: 50 }, signal),
  })

  const mineItems = mineQuery.data?.items ?? []
  const publicItems = publicQuery.data?.items ?? []
  const visibleItems = scope === 'mine' ? mineItems : publicItems
  const isListLoading = scope === 'mine' ? mineQuery.isLoading : publicQuery.isLoading

  const worldbookNameMap = useMemo(() => {
    const map = new Map<string, string>()
    for (const wb of [...mineItems, ...publicItems]) {
      map.set(wb.id, wb.name)
    }
    return map
  }, [mineItems, publicItems])

  const mineIdSet = useMemo(() => new Set(mineItems.map((wb) => wb.id)), [mineItems])
  const mountedSet = useMemo(() => new Set(mountedWorldbookIds), [mountedWorldbookIds])
  const hitSet = useMemo(() => new Set(hitWorldbookIds), [hitWorldbookIds])

  const createBookMutation = useMutation({
    mutationFn: (payload: ApiSchema<'WorldBookCreateRequest'>) => createWorldBook(payload),
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.worldbooks() })
      toast.success(`已创建世界书「${created.name}」`)
      setCreateBookOpen(false)
      setNewBookName('')
      setNewBookDesc('')
      setNewBookBudget('2048')
      setNewBookPublic(false)
      setScope('mine')
      setExpandedId(created.id)
    },
    onError: (err) => toast.error(extractErrorMessage(err, '创建世界书失败')),
  })

  const handleToggleMount = async (wb: ApiSchema<'WorldBookSummaryData'>) => {
    const isMounted = mountedSet.has(wb.id)
    const nextIds = isMounted
      ? mountedWorldbookIds.filter((id) => id !== wb.id)
      : Array.from(new Set([...mountedWorldbookIds, wb.id]))
    setMountingId(wb.id)
    try {
      await onUpdateMountedIds(nextIds)
      toast.success(isMounted ? `已卸载世界书「${wb.name}」` : `已挂载世界书「${wb.name}」`)
    } catch (err) {
      toast.error(extractErrorMessage(err, '更新会话世界书挂载失败'))
    } finally {
      setMountingId(null)
    }
  }

  const handleCreateBookSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const trimmed = newBookName.trim()
    if (!trimmed) {
      toast.error('请输入世界书名称')
      return
    }
    const budget = Number.parseInt(newBookBudget, 10)
    createBookMutation.mutate({
      name: trimmed,
      description: newBookDesc.trim(),
      token_budget: Number.isFinite(budget) ? Math.min(32000, Math.max(128, budget)) : 2048,
      is_public: newBookPublic,
      character_id: bindCharacter && characterId ? characterId : null,
    })
  }

  return (
    <div className="flex flex-col gap-4" data-session-id={sessionId}>
      <section
        aria-label="本轮实时命中世界书"
        className={cn(
          'rounded-2xl border p-3.5 transition-colors',
          hitWorldbookIds.length > 0
            ? 'border-amber-400/35 bg-amber-500/[0.07]'
            : 'border-white/[0.08] bg-white/[0.02]',
        )}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
            <h3 className="m-0 text-xs font-semibold tracking-wide text-[var(--naro-text)]">本轮实时命中</h3>
          </div>
          <Badge tone={hitWorldbookIds.length > 0 ? 'amber' : 'outline'} className="tabular-nums">
            命中 {hitWorldbookIds.length} 本
          </Badge>
        </div>

        {hitWorldbookIds.length > 0 ? (
          <div className="mt-2.5 flex flex-wrap gap-1.5">
            {hitWorldbookIds.map((wbId) => (
              <Button
                key={wbId}
                variant="ghost"
                size="sm"
                className="h-7 border-amber-400/30 bg-amber-500/15 px-2.5 text-xs text-[var(--naro-amber-bright)] hover:bg-amber-500/25"
                onClick={() => setExpandedId((prev) => (prev === wbId ? null : wbId))}
              >
                <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{worldbookNameMap.get(wbId) ?? `世界书 ${wbId.slice(0, 8)}`}</span>
              </Button>
            ))}
          </div>
        ) : (
          <p className="mt-2 mb-0 text-xs leading-relaxed text-[var(--naro-text-muted)]">
            本轮对话尚未触发世界书召回，发送消息后将在此实时高亮 Aho-Corasick 与语义命中的世界书。
          </p>
        )}
      </section>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5" role="tablist" aria-label="世界书库视图">
          <Button
            role="tab"
            aria-selected={scope === 'mine'}
            variant={scope === 'mine' ? 'primary' : 'ghost'}
            size="sm"
            onClick={() => setScope('mine')}
          >
            我的 ({mineItems.length})
          </Button>
          <Button
            role="tab"
            aria-selected={scope === 'public'}
            variant={scope === 'public' ? 'primary' : 'ghost'}
            size="sm"
            onClick={() => setScope('public')}
          >
            公开库 ({publicItems.length})
          </Button>
        </div>

        <Button variant="amber" size="sm" onClick={() => setCreateBookOpen((prev) => !prev)}>
          <Plus className="h-3.5 w-3.5" aria-hidden="true" />
          新建世界书
        </Button>
      </div>

      {createBookOpen ? (
        <form
          onSubmit={handleCreateBookSubmit}
          className="flex flex-col gap-3 rounded-2xl border border-amber-400/25 bg-[#121216] p-3.5"
        >
          <div className="flex flex-col gap-1.5">
            <FieldLabel htmlFor="wb-new-name" required>
              世界书名称
            </FieldLabel>
            <Input
              id="wb-new-name"
              value={newBookName}
              maxLength={120}
              placeholder="如：赛博雾都设定集"
              onChange={(e) => setNewBookName(e.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <FieldLabel htmlFor="wb-new-desc">用途说明</FieldLabel>
            <Textarea
              id="wb-new-desc"
              rows={2}
              value={newBookDesc}
              placeholder="简述核心设定与触发范围…"
              onChange={(e) => setNewBookDesc(e.target.value)}
            />
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="flex flex-col gap-1.5">
              <FieldLabel htmlFor="wb-new-budget" hint="单轮上限">
                Token 预算
              </FieldLabel>
              <Input
                id="wb-new-budget"
                type="number"
                min={128}
                max={32000}
                value={newBookBudget}
                onChange={(e) => setNewBookBudget(e.target.value)}
              />
            </div>
            <div className="flex flex-col justify-end gap-2 pb-1">
              <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-[var(--naro-text-secondary)]">
                <input
                  type="checkbox"
                  checked={newBookPublic}
                  onChange={(e) => setNewBookPublic(e.target.checked)}
                  className="h-4 w-4 rounded accent-[var(--naro-amber)]"
                />
                设为公开共享
              </label>
              {characterId ? (
                <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-[var(--naro-text-secondary)]">
                  <input
                    type="checkbox"
                    checked={bindCharacter}
                    onChange={(e) => setBindCharacter(e.target.checked)}
                    className="h-4 w-4 rounded accent-[var(--naro-amber)]"
                  />
                  绑定当前角色
                </label>
              ) : null}
            </div>
          </div>
          <div className="flex items-center justify-end gap-2">
            <Button variant="ghost" size="sm" onClick={() => setCreateBookOpen(false)}>
              取消
            </Button>
            <Button type="submit" variant="primary" size="sm" loading={createBookMutation.isPending}>
              创建
            </Button>
          </div>
        </form>
      ) : null}

      {isListLoading ? (
        <div className="flex flex-col gap-2.5">
          <Skeleton className="h-20 w-full" />
          <Skeleton className="h-20 w-full" />
        </div>
      ) : visibleItems.length === 0 ? (
        <EmptyState
          icon={<BookOpen className="h-5 w-5" aria-hidden="true" />}
          title={scope === 'mine' ? '暂无个人世界书' : '暂无公开世界书'}
          description={scope === 'mine' ? '新建一本单轨世界书，将设定词条挂载至当前会话。' : '公开世界书库当前为空。'}
          className="py-8"
        />
      ) : (
        <div className="flex flex-col gap-2.5">
          {visibleItems.map((wb) => {
            const isMounted = mountedSet.has(wb.id)
            const isHit = hitSet.has(wb.id)
            const isExpanded = expandedId === wb.id

            return (
              <div
                key={wb.id}
                className={cn(
                  'rounded-2xl border p-3.5 transition-colors',
                  isHit
                    ? 'border-amber-400/40 bg-amber-500/[0.06]'
                    : isMounted
                      ? 'border-white/[0.16] bg-[#14141a]'
                      : 'border-white/[0.08] bg-[#121216]',
                )}
              >
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="truncate text-sm font-semibold text-[var(--naro-text)]">{wb.name}</span>
                  {isHit ? <Badge tone="amber">本轮命中</Badge> : null}
                  {isMounted ? <Badge tone="success">已挂载</Badge> : null}
                  {wb.is_public ? <Badge tone="outline">公开</Badge> : null}
                </div>
                {wb.description ? (
                  <p className="mt-1 mb-0 line-clamp-2 text-xs text-[var(--naro-text-muted)]">{wb.description}</p>
                ) : null}
                <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] tabular-nums text-[var(--naro-text-muted)]">
                  <span>{wb.entry_count ?? 0} 词条</span>
                  <span>·</span>
                  <span>预算 {wb.token_budget ?? 2048} tok</span>
                </div>

                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-2.5">
                  <Button
                    variant={isMounted ? 'ghost' : 'primary'}
                    size="sm"
                    loading={mountingId === wb.id}
                    onClick={() => {
                      void handleToggleMount(wb)
                    }}
                  >
                    {isMounted ? (
                      <>
                        <Unlink className="h-3.5 w-3.5" aria-hidden="true" />
                        卸载
                      </>
                    ) : (
                      <>
                        <Link2 className="h-3.5 w-3.5" aria-hidden="true" />
                        挂载到会话
                      </>
                    )}
                  </Button>

                  <Button
                    variant="subtle"
                    size="sm"
                    onClick={() => setExpandedId((prev) => (prev === wb.id ? null : wb.id))}
                  >
                    {isExpanded ? (
                      <>
                        收起详情
                        <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                      </>
                    ) : (
                      <>
                        管理词条与测试
                        <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                      </>
                    )}
                  </Button>
                </div>

                {isExpanded ? (
                  <WorldBookDetailPanel
                    key={wb.id}
                    worldbookId={wb.id}
                    characterId={characterId}
                    currentUserId={currentUserId}
                    isOwnedInMineList={mineIdSet.has(wb.id)}
                  />
                ) : null}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
