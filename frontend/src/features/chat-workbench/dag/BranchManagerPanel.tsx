import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { GitBranch, GitBranchPlus, ListTree, Network, RefreshCw, RotateCcw } from 'lucide-react'
import { type KeyboardEvent, useMemo, useState } from 'react'
import { toast } from 'sonner'
import { AdaptiveSheet } from '@/components/primitives/AdaptiveSheet'
import { Button } from '@/components/primitives/Button'
import { Badge, Skeleton } from '@/components/primitives/Card'
import { ConfirmDialog } from '@/components/primitives/ConfirmDialog'
import { FieldLabel, Input } from '@/components/primitives/Input'
import { BRANCH_NAME_MAX_LEN, BranchListSection } from '@/features/chat-workbench/dag/BranchListSection'
import { StoryDagCanvas } from '@/features/chat-workbench/dag/StoryDagCanvas'
import {
  fetchSessionTree,
  forkSessionBranch,
  switchSessionBranch,
  truncateSessionBranch,
  updateSessionBranch,
} from '@/services/chatWorkbenchApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'

type ConfirmAction =
  | { kind: 'archive'; branch: ApiSchema<'StoryBranchData'> }
  | { kind: 'truncate'; branchId: string; branchName: string; messageId: string; preview: string }

export interface BranchManagerPanelProps {
  sessionId: string
  onBranchChanged?: (branchId: string) => void
}

function validateBranchName(raw: string): string | null {
  const cleaned = raw.trim()
  if (cleaned && cleaned.length <= BRANCH_NAME_MAX_LEN) return cleaned
  toast.error(`分支名称长度须在 1 至 ${BRANCH_NAME_MAX_LEN} 字符之间`)
  return null
}

function getConfirmCopy(action: ConfirmAction | null) {
  if (!action) return { title: '', label: '确认', description: '' }
  if (action.kind === 'archive') {
    return {
      title: '确认归档剧情分支',
      label: '确认归档',
      description: `确定归档分支「${action.branch.name}」吗？归档后仍可随时恢复；若该分支正处于激活状态，会话将自动切回默认主线分支。`,
    }
  }
  return {
    title: '确认回溯截断分支',
    label: '确认回溯截断',
    description: `确定将分支「${action.branchName}」回溯截断至节点「${action.preview}」吗？仅移除该节点之后属于本分支的独占消息，不会破坏跨分支共享祖先或其他分支的既有剧情。`,
  }
}

/**
 * 对话工作台右侧 Inspector「分支树」完整面板，整合 DAG 交互画布与分支时间轴清单双视图。
 *
 * 支持切换分支、从任意节点分叉、内联重命名、经 `ConfirmDialog` 确认的归档与回溯截断，
 * 变更完成后自动刷新 `sessionTree`、`sessionDetail` 与 `sessionMessages` 缓存并通知父工作台。
 */
export function BranchManagerPanel({ sessionId, onBranchChanged }: BranchManagerPanelProps) {
  const queryClient = useQueryClient()
  const [viewMode, setViewMode] = useState<'canvas' | 'list'>('canvas')
  const [forkDialog, setForkDialog] = useState<{ messageId: string; name: string } | null>(null)
  const [confirmAction, setConfirmAction] = useState<ConfirmAction | null>(null)

  const treeQuery = useQuery({
    queryKey: queryKeys.sessionTree(sessionId),
    queryFn: ({ signal }) => fetchSessionTree(sessionId, signal),
    enabled: Boolean(sessionId),
  })

  const syncAfterChange = async (nextBranchId?: string | null) => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: queryKeys.sessionTree(sessionId) }),
      queryClient.invalidateQueries({ queryKey: queryKeys.sessionDetail(sessionId) }),
      queryClient.invalidateQueries({ queryKey: queryKeys.sessionMessages(sessionId) }),
    ])
    if (nextBranchId) onBranchChanged?.(nextBranchId)
  }

  const switchMutation = useMutation({
    mutationFn: (branchId: string) => switchSessionBranch(sessionId, branchId),
    onSuccess: async (branch) => {
      await syncAfterChange(branch.id)
      toast.success(`已切换至分支「${branch.name}」`)
    },
    onError: (err) => toast.error(extractErrorMessage(err, '切换分支失败，请稍后重试')),
  })

  const forkMutation = useMutation({
    mutationFn: (payload: ApiSchema<'ForkBranchRequest'>) => forkSessionBranch(sessionId, payload),
    onSuccess: async (branch) => {
      setForkDialog(null)
      await syncAfterChange(branch.id)
      toast.success(`已创建并切换至新分支「${branch.name}」`)
    },
    onError: (err) => toast.error(extractErrorMessage(err, '创建分叉分支失败，请稍后重试')),
  })

  const updateBranchMutation = useMutation({
    mutationFn: (vars: {
      branchId: string
      payload: ApiSchema<'UpdateBranchRequest'>
      successMessage: string
      fallbackBranchId?: string | null
    }) => updateSessionBranch(sessionId, vars.branchId, vars.payload).then(() => vars),
    onSuccess: async ({ successMessage, payload, fallbackBranchId }) => {
      setConfirmAction(null)
      await syncAfterChange(payload.status === 'archived' ? fallbackBranchId : null)
      toast.success(successMessage)
    },
    onError: (err) => toast.error(extractErrorMessage(err, '分支更新失败，请稍后重试')),
  })

  const truncateMutation = useMutation({
    mutationFn: (vars: { branchId: string; keepUntilMessageId: string }) =>
      truncateSessionBranch(sessionId, vars.branchId, { keep_until_message_id: vars.keepUntilMessageId }),
    onSuccess: async (result) => {
      setConfirmAction(null)
      await syncAfterChange(result.branch.id)
      const count = result.deleted_count ?? 0
      toast.success(count > 0 ? `已回溯截断分支，移除 ${count} 条独占后续消息` : '分支已定位至目标节点')
    },
    onError: (err) => toast.error(extractErrorMessage(err, '回溯截断分支失败，请稍后重试')),
  })

  const dag = treeQuery.data
  const branches = dag?.branches ?? []
  const activeBranchId = dag?.active_branch_id ?? null

  const { branchNameById, nodePreviewById, defaultBranchId, activeBranches, archivedBranches } = useMemo(() => {
    const rawNodes = dag?.nodes ?? []
    return {
      branchNameById: new Map(branches.map((b) => [b.id, b.name])),
      nodePreviewById: new Map(rawNodes.map((n) => [n.id, (n.summary ?? '').trim() || '（暂无消息摘要）'])),
      defaultBranchId: branches.find((b) => b.is_default)?.id ?? null,
      activeBranches: branches.filter((b) => b.status !== 'archived'),
      archivedBranches: branches.filter((b) => b.status === 'archived'),
    }
  }, [branches, dag?.nodes])

  const openForkModal = (messageId: string) => setForkDialog({ messageId, name: `分支 ${branches.length + 1}` })

  const submitFork = () => {
    const name = forkDialog ? validateBranchName(forkDialog.name) : null
    if (forkDialog && name) forkMutation.mutate({ from_message_id: forkDialog.messageId, name, switch_to_new: true })
  }

  const handleRenameBranch = (branchId: string, nextName: string): boolean => {
    const name = validateBranchName(nextName)
    if (!name) return false
    updateBranchMutation.mutate({ branchId, payload: { name }, successMessage: '分支名称已更新' })
    return true
  }

  const handleForkKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Enter') {
      event.preventDefault()
      submitFork()
    }
  }

  const handleConfirmDialog = () => {
    if (!confirmAction) return
    if (confirmAction.kind === 'archive') {
      const { branch } = confirmAction
      updateBranchMutation.mutate({
        branchId: branch.id,
        payload: { status: 'archived' },
        successMessage: `分支「${branch.name}」已归档`,
        fallbackBranchId: branch.id === activeBranchId ? defaultBranchId : null,
      })
      return
    }
    truncateMutation.mutate({ branchId: confirmAction.branchId, keepUntilMessageId: confirmAction.messageId })
  }

  const confirmCopy = getConfirmCopy(confirmAction)
  const refetchTree = () => void treeQuery.refetch()

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <GitBranch className="h-4 w-4 text-amber-400" aria-hidden="true" />
          <span className="text-sm font-semibold text-[var(--naro-text)]">剧情分支树</span>
          <Badge tone="neutral" className="tabular-nums">
            {activeBranches.length} 活跃
          </Badge>
        </div>
        <div className="flex items-center gap-1.5">
          <div
            role="group"
            aria-label="切换分支树视图"
            className="inline-flex items-center rounded-xl border border-white/[0.08] bg-white/[0.03] p-0.5"
          >
            <Button
              variant={viewMode === 'canvas' ? 'amber' : 'subtle'}
              size="sm"
              aria-pressed={viewMode === 'canvas'}
              onClick={() => setViewMode('canvas')}
              className="h-7 rounded-lg px-2.5 text-xs"
            >
              <Network className="h-3.5 w-3.5" aria-hidden="true" />
              DAG 画布
            </Button>
            <Button
              variant={viewMode === 'list' ? 'amber' : 'subtle'}
              size="sm"
              aria-pressed={viewMode === 'list'}
              onClick={() => setViewMode('list')}
              className="h-7 rounded-lg px-2.5 text-xs"
            >
              <ListTree className="h-3.5 w-3.5" aria-hidden="true" />
              分支列表
            </Button>
          </div>
          <Button
            variant="ghost"
            size="icon"
            aria-label="刷新分支树"
            loading={treeQuery.isFetching && !treeQuery.isPending}
            onClick={refetchTree}
            className="h-8 w-8 rounded-lg"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
        </div>
      </div>

      {treeQuery.isPending ? (
        <Skeleton aria-busy="true" className="h-[320px] w-full rounded-2xl" />
      ) : treeQuery.isError ? (
        <div className="flex flex-col items-start gap-2.5 rounded-xl border border-red-400/25 bg-[var(--naro-danger-soft)] p-4">
          <p className="m-0 text-xs text-red-200">{extractErrorMessage(treeQuery.error, '剧情分支树加载失败')}</p>
          <Button variant="ghost" size="sm" onClick={refetchTree}>
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            重新加载
          </Button>
        </div>
      ) : viewMode === 'canvas' && dag ? (
        <StoryDagCanvas
          dag={dag}
          onSwitchBranch={(id) => switchMutation.mutate(id)}
          onForkFromNode={openForkModal}
          onTruncateNode={(branchId, messageId) =>
            setConfirmAction({
              kind: 'truncate',
              branchId,
              branchName: branchNameById.get(branchId) ?? '当前分支',
              messageId,
              preview: nodePreviewById.get(messageId) ?? '所选节点',
            })
          }
        />
      ) : (
        <BranchListSection
          activeBranches={activeBranches}
          archivedBranches={archivedBranches}
          activeBranchId={activeBranchId}
          nodePreviewById={nodePreviewById}
          switchingBranchId={switchMutation.isPending ? (switchMutation.variables ?? null) : null}
          updatingBranch={updateBranchMutation.isPending}
          onSwitchBranch={(id) => switchMutation.mutate(id)}
          onForkFromMessage={openForkModal}
          onRenameBranch={handleRenameBranch}
          onRestoreBranch={(branch) =>
            updateBranchMutation.mutate({
              branchId: branch.id,
              payload: { status: 'active' },
              successMessage: `已恢复分支「${branch.name}」`,
            })
          }
          onRequestArchive={(branch) => setConfirmAction({ kind: 'archive', branch })}
        />
      )}

      <AdaptiveSheet
        open={Boolean(forkDialog)}
        onOpenChange={(next) => !next && setForkDialog(null)}
        title="从节点创建新剧情分叉"
        description="新分支将继承该节点之前的全部上下文，并立即切换为当前活跃分支。"
        desktopVariant="modal"
        className="max-w-md"
      >
        <div className="flex flex-col gap-4">
          {forkDialog ? (
            <div className="rounded-xl border border-white/[0.08] bg-white/[0.03] px-3 py-2.5">
              <span className="text-[11px] text-[var(--naro-text-muted)]">分叉起点摘要</span>
              <p className="m-0 mt-1 line-clamp-2 text-xs text-[var(--naro-text-secondary)]">
                {nodePreviewById.get(forkDialog.messageId) ?? '所选消息节点'}
              </p>
            </div>
          ) : null}
          <div className="flex flex-col gap-1.5">
            <FieldLabel htmlFor="fork-branch-name-input" required hint={`最多 ${BRANCH_NAME_MAX_LEN} 字`}>
              新分支名称
            </FieldLabel>
            <Input
              id="fork-branch-name-input"
              value={forkDialog?.name ?? ''}
              maxLength={BRANCH_NAME_MAX_LEN}
              placeholder="例如：黑化结局线、隐藏线索支线"
              onChange={(e) => forkDialog && setForkDialog({ ...forkDialog, name: e.target.value })}
              onKeyDown={handleForkKeyDown}
            />
          </div>
          <div className="flex items-center justify-end gap-2">
            <Button variant="ghost" size="md" disabled={forkMutation.isPending} onClick={() => setForkDialog(null)}>
              取消
            </Button>
            <Button variant="amber" size="md" loading={forkMutation.isPending} onClick={submitFork}>
              <GitBranchPlus className="h-4 w-4" aria-hidden="true" />
              创建并切换
            </Button>
          </div>
        </div>
      </AdaptiveSheet>

      <ConfirmDialog
        open={Boolean(confirmAction)}
        onOpenChange={(next) => !next && setConfirmAction(null)}
        title={confirmCopy.title}
        description={confirmCopy.description}
        confirmLabel={confirmCopy.label}
        destructive
        loading={updateBranchMutation.isPending || truncateMutation.isPending}
        onConfirm={handleConfirmDialog}
      />
    </div>
  )
}
