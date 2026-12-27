import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, FlaskConical, Pencil, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { Badge, Skeleton } from '@/components/primitives/Card'
import { ConfirmDialog } from '@/components/primitives/ConfirmDialog'
import { Input } from '@/components/primitives/Input'
import {
  WORLDBOOK_POSITION_LABELS,
  WorldBookEntryForm,
  type WorldBookEntryPosition,
} from '@/features/chat-workbench/ecosystem/WorldBookEntryForm'
import {
  createWorldBookEntry,
  deleteWorldBookEntry,
  fetchWorldBookDetail,
  testWorldBookRecall,
  updateWorldBookEntry,
} from '@/services/ecosystemApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'

const RECALL_SOURCE_META: Record<
  ApiSchema<'WorldBookHit'>['source'],
  { label: string; tone: 'amber' | 'success' | 'neutral' }
> = {
  constant: { label: '常驻', tone: 'amber' },
  keyword: { label: '关键词', tone: 'success' },
  semantic: { label: '语义', tone: 'neutral' },
}

export interface WorldBookDetailPanelProps {
  /** 目标世界书 ID。 */
  worldbookId: string
  /** 可选当前会话关联角色卡 ID（用于召回调测上下文）。 */
  characterId?: string
  /** 当前登录用户 ID，用于判定词条编辑权限。 */
  currentUserId: string | null
  /** 是否属于当前用户的「我的世界书」列表。 */
  isOwnedInMineList: boolean
}

/**
 * 单轨世界书展开详情面板。
 * 负责加载世界书词条清单、词条新增/编辑/启停/确认删除，以及内置 Aho-Corasick 与语义混合召回调测。
 */
export function WorldBookDetailPanel({
  worldbookId,
  characterId,
  currentUserId,
  isOwnedInMineList,
}: WorldBookDetailPanelProps) {
  const queryClient = useQueryClient()
  const [entryFormMode, setEntryFormMode] = useState<'closed' | 'create' | 'edit'>('closed')
  const [editingEntry, setEditingEntry] = useState<ApiSchema<'WorldBookEntryData'> | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<ApiSchema<'WorldBookEntryData'> | null>(null)
  const [togglingEntryId, setTogglingEntryId] = useState<string | null>(null)
  const [recallQuery, setRecallQuery] = useState('')
  const [recallResult, setRecallResult] = useState<ApiSchema<'WorldBookRecallResult'> | null>(null)

  const detailQuery = useQuery({
    queryKey: queryKeys.worldbookDetail(worldbookId),
    queryFn: ({ signal }) => fetchWorldBookDetail(worldbookId, signal),
  })

  const saveEntryMutation = useMutation({
    mutationFn: async (payload: ApiSchema<'WorldBookEntryCreateRequest'>) => {
      if (entryFormMode === 'edit' && editingEntry) {
        return updateWorldBookEntry(worldbookId, editingEntry.id, payload)
      }
      return createWorldBookEntry(worldbookId, payload)
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.worldbookDetail(worldbookId) })
      await queryClient.invalidateQueries({ queryKey: queryKeys.worldbooks() })
      toast.success(entryFormMode === 'edit' ? '已保存词条修改' : '已新增世界书词条')
      setEntryFormMode('closed')
      setEditingEntry(null)
    },
    onError: (err) => toast.error(extractErrorMessage(err, '保存词条失败')),
  })

  const deleteEntryMutation = useMutation({
    mutationFn: (entryId: string) => deleteWorldBookEntry(worldbookId, entryId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.worldbookDetail(worldbookId) })
      await queryClient.invalidateQueries({ queryKey: queryKeys.worldbooks() })
      toast.success('已删除词条')
      setDeleteTarget(null)
    },
    onError: (err) => toast.error(extractErrorMessage(err, '删除词条失败')),
  })

  const recallMutation = useMutation({
    mutationFn: (queryText: string) =>
      testWorldBookRecall(worldbookId, {
        query_text: queryText,
        character_id: characterId ?? null,
      }),
    onSuccess: (data) => setRecallResult(data),
    onError: (err) => toast.error(extractErrorMessage(err, '召回测试失败')),
  })

  const handleToggleEntryEnabled = async (entry: ApiSchema<'WorldBookEntryData'>) => {
    setTogglingEntryId(entry.id)
    try {
      await updateWorldBookEntry(worldbookId, entry.id, { enabled: !(entry.enabled ?? true) })
      await queryClient.invalidateQueries({ queryKey: queryKeys.worldbookDetail(worldbookId) })
      toast.success(entry.enabled === false ? '已启用词条' : '已停用词条')
    } catch (err) {
      toast.error(extractErrorMessage(err, '切换词条状态失败'))
    } finally {
      setTogglingEntryId(null)
    }
  }

  if (detailQuery.isLoading) {
    return <Skeleton className="h-24 w-full" />
  }

  if (detailQuery.isError || !detailQuery.data) {
    return <p className="m-0 text-xs text-[var(--naro-danger)]">加载世界书详情失败，请稍后重试。</p>
  }

  const detail = detailQuery.data
  const entries = detail.entries ?? []
  const canEdit = isOwnedInMineList || (currentUserId !== null && detail.owner_user_id === currentUserId)

  return (
    <div className="mt-3 flex flex-col gap-3 border-t border-white/[0.08] pt-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium tabular-nums text-[var(--naro-text-secondary)]">
          词条列表（{entries.length}）· v{detail.version ?? 1}
        </span>
        {canEdit ? (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setEditingEntry(null)
              setEntryFormMode('create')
            }}
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            新增词条
          </Button>
        ) : null}
      </div>

      {entryFormMode !== 'closed' && canEdit ? (
        <WorldBookEntryForm
          initialEntry={entryFormMode === 'edit' ? editingEntry : null}
          submitting={saveEntryMutation.isPending}
          onSubmit={(payload) => saveEntryMutation.mutate(payload)}
          onCancel={() => {
            setEntryFormMode('closed')
            setEditingEntry(null)
          }}
        />
      ) : null}

      {entries.length === 0 ? (
        <p className="m-0 rounded-xl border border-dashed border-white/[0.08] px-3 py-4 text-center text-xs text-[var(--naro-text-muted)]">
          当前世界书尚无词条
        </p>
      ) : (
        <div className="flex flex-col gap-2">
          {entries.map((entry) => {
            const posKey = (entry.position ?? 'before_char') as WorldBookEntryPosition
            const isEnabled = entry.enabled !== false
            return (
              <div
                key={entry.id}
                className={cn('rounded-xl border border-white/[0.08] bg-[#0e0e12] p-2.5', !isEnabled && 'opacity-60')}
              >
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-xs font-semibold text-[var(--naro-text)]">{entry.title || '未命名词条'}</span>
                  {entry.constant ? <Badge tone="amber">常驻</Badge> : null}
                  <Badge tone="outline">{WORLDBOOK_POSITION_LABELS[posKey] ?? posKey}</Badge>
                  {entry.has_embedding ? <Badge tone="neutral">已向量化</Badge> : null}
                  {!isEnabled ? <Badge tone="danger">已停用</Badge> : null}
                </div>

                {(entry.keys ?? []).length > 0 ? (
                  <p className="mt-1 mb-0 text-[11px] text-[var(--naro-amber-bright)]">
                    关键词：{(entry.keys ?? []).join(' / ')}
                  </p>
                ) : null}

                <p className="mt-1 mb-0 line-clamp-2 text-xs text-[var(--naro-text-secondary)]">{entry.content}</p>

                {canEdit ? (
                  <div className="mt-2 flex flex-wrap items-center justify-end gap-1.5">
                    <Button
                      variant="subtle"
                      size="sm"
                      loading={togglingEntryId === entry.id}
                      onClick={() => {
                        void handleToggleEntryEnabled(entry)
                      }}
                    >
                      {isEnabled ? '停用' : '启用'}
                    </Button>
                    <Button
                      variant="subtle"
                      size="sm"
                      aria-label={`编辑词条 ${entry.title || entry.id}`}
                      onClick={() => {
                        setEditingEntry(entry)
                        setEntryFormMode('edit')
                      }}
                    >
                      <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                      编辑
                    </Button>
                    <Button
                      variant="danger"
                      size="sm"
                      aria-label={`删除词条 ${entry.title || entry.id}`}
                      onClick={() => setDeleteTarget(entry)}
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      删除
                    </Button>
                  </div>
                ) : null}
              </div>
            )
          })}
        </div>
      )}

      <div className="flex flex-col gap-2.5 rounded-xl border border-white/[0.08] bg-[#0c0c10] p-3">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--naro-text)]">
          <FlaskConical className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />
          召回测试
        </div>
        <div className="flex flex-col gap-2 sm:flex-row">
          <Input
            aria-label="召回测试文本"
            value={recallQuery}
            placeholder="输入对话片段测试关键词与语义召回…"
            onChange={(e) => setRecallQuery(e.target.value)}
          />
          <Button
            variant="amber"
            size="md"
            loading={recallMutation.isPending}
            onClick={() => recallMutation.mutate(recallQuery.trim())}
          >
            测试召回
          </Button>
        </div>

        {recallResult ? (
          <div className="flex flex-col gap-2 pt-1">
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] tabular-nums text-[var(--naro-text-muted)]">
              <span>命中 {recallResult.hits?.length ?? 0} 条</span>
              {(recallResult.truncated_count ?? 0) > 0 ? (
                <span>超出预算截断 {recallResult.truncated_count} 条</span>
              ) : null}
            </div>

            {recallResult.degraded_semantic ? (
              <div className="flex items-start gap-2 rounded-lg border border-amber-400/35 bg-amber-500/10 p-2.5 text-xs text-[var(--naro-amber-bright)]">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>
                  语义通道已平滑降级，仅使用常驻与关键词召回
                  {recallResult.degrade_reason ? `（${recallResult.degrade_reason}）` : ''}
                </span>
              </div>
            ) : null}

            {(recallResult.hits ?? []).length === 0 ? (
              <p className="m-0 text-xs text-[var(--naro-text-muted)]">未命中任何词条。</p>
            ) : (
              (recallResult.hits ?? []).map((hit) => {
                const sourceMeta = RECALL_SOURCE_META[hit.source]
                return (
                  <div key={hit.entry_id} className="rounded-lg border border-white/[0.06] bg-white/[0.03] p-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <div className="flex items-center gap-1.5">
                        <Badge tone={sourceMeta.tone}>{sourceMeta.label}</Badge>
                        <span className="text-xs font-medium text-[var(--naro-text)]">{hit.title || '未命名词条'}</span>
                      </div>
                      <span className="text-[11px] tabular-nums text-[var(--naro-text-muted)]">
                        分值 {hit.score.toFixed(2)} · {hit.token_count} tok
                      </span>
                    </div>
                    <p className="mt-1 mb-0 line-clamp-2 text-xs text-[var(--naro-text-secondary)]">{hit.content}</p>
                  </div>
                )
              })
            )}
          </div>
        ) : null}
      </div>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null)
        }}
        title="确认删除世界书词条"
        description={`确定要永久删除词条「${deleteTarget?.title || '未命名词条'}」吗？删除后将同步递增世界书版本号。`}
        confirmLabel="确认删除"
        destructive
        loading={deleteEntryMutation.isPending}
        onConfirm={() => {
          if (!deleteTarget) return
          deleteEntryMutation.mutate(deleteTarget.id)
        }}
      />
    </div>
  )
}
