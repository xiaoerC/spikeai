import { Archive, ArchiveRestore, Check, GitBranchPlus, ListTree, Pencil, X } from 'lucide-react'
import { type KeyboardEvent, useState } from 'react'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState } from '@/components/primitives/Card'
import { Input } from '@/components/primitives/Input'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'

export const BRANCH_NAME_MAX_LEN = 120

export interface BranchListSectionProps {
  activeBranches: ApiSchema<'StoryBranchData'>[]
  archivedBranches: ApiSchema<'StoryBranchData'>[]
  activeBranchId: string | null
  nodePreviewById: ReadonlyMap<string, string>
  switchingBranchId: string | null
  updatingBranch: boolean
  onSwitchBranch: (branchId: string) => void
  onForkFromMessage: (messageId: string) => void
  onRenameBranch: (branchId: string, nextName: string) => boolean
  onRestoreBranch: (branch: ApiSchema<'StoryBranchData'>) => void
  onRequestArchive: (branch: ApiSchema<'StoryBranchData'>) => void
}

const SM_BTN = 'h-7 px-2.5 text-xs'
const ICON_BTN = 'h-7 w-7 rounded-lg'

/**
 * 剧情分支时间轴清单子面板，负责展示活跃与已归档分支并提供切换、分叉、内联重命名与归档恢复入口。
 */
export function BranchListSection({
  activeBranches,
  archivedBranches,
  activeBranchId,
  nodePreviewById,
  switchingBranchId,
  updatingBranch,
  onSwitchBranch,
  onForkFromMessage,
  onRenameBranch,
  onRestoreBranch,
  onRequestArchive,
}: BranchListSectionProps) {
  const [renameState, setRenameState] = useState<{ branchId: string; draft: string } | null>(null)

  const submitRename = () => {
    if (!renameState) return
    if (onRenameBranch(renameState.branchId, renameState.draft)) {
      setRenameState(null)
    }
  }

  const handleRenameKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Enter') {
      event.preventDefault()
      submitRename()
    } else if (event.key === 'Escape') {
      setRenameState(null)
    }
  }

  if (activeBranches.length === 0 && archivedBranches.length === 0) {
    return (
      <EmptyState
        icon={<ListTree className="h-5 w-5" aria-hidden="true" />}
        title="暂无剧情分支记录"
        description="发送消息后将自动建立默认主线分支，并支持任意历史节点分叉。"
      />
    )
  }

  const renderBranchRow = (branch: ApiSchema<'StoryBranchData'>) => {
    const isCurrent = branch.id === activeBranchId
    const isArchived = branch.status === 'archived'
    const isEditing = renameState?.branchId === branch.id
    const headId = branch.head_message_id ?? null
    const headPreview = headId ? nodePreviewById.get(headId) : null

    return (
      <div
        key={branch.id}
        data-testid={`branch-item-${branch.id}`}
        className={cn(
          'flex flex-col gap-2 rounded-xl border p-3 transition-colors duration-150',
          isCurrent ? 'border-amber-400/45 bg-[#181612]' : 'border-white/[0.08] bg-[#131318] hover:border-white/[0.15]',
          isArchived && 'opacity-70',
        )}
      >
        {isEditing ? (
          <div className="flex items-center gap-1.5">
            <Input
              value={renameState.draft}
              maxLength={BRANCH_NAME_MAX_LEN}
              aria-label="编辑分支名称"
              onChange={(e) => setRenameState({ branchId: branch.id, draft: e.target.value })}
              onKeyDown={handleRenameKeyDown}
              className="h-8 text-xs"
            />
            <Button
              variant="amber"
              size="icon"
              aria-label="保存分支名称"
              loading={updatingBranch}
              onClick={submitRename}
              className="h-8 w-8 rounded-lg"
            >
              <Check className="h-3.5 w-3.5" aria-hidden="true" />
            </Button>
            <Button
              variant="subtle"
              size="icon"
              aria-label="取消重命名"
              onClick={() => setRenameState(null)}
              className="h-8 w-8 rounded-lg"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </Button>
          </div>
        ) : (
          <>
            <div className="min-w-0 flex flex-col gap-1">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="truncate text-sm font-medium text-[var(--naro-text)]">{branch.name}</span>
                {branch.is_default ? <Badge tone="neutral">主线</Badge> : null}
                {isCurrent ? <Badge tone="amber">当前</Badge> : null}
                {isArchived ? <Badge tone="outline">已归档</Badge> : null}
              </div>
              <p className="m-0 line-clamp-1 text-xs text-[var(--naro-text-muted)]">
                {headPreview ? `最新节点：${headPreview}` : '尚无消息节点'}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {!isArchived ? (
                <Button
                  variant={isCurrent ? 'subtle' : 'amber'}
                  size="sm"
                  disabled={isCurrent || Boolean(switchingBranchId)}
                  loading={switchingBranchId === branch.id}
                  onClick={() => onSwitchBranch(branch.id)}
                  className={SM_BTN}
                >
                  {isCurrent ? '当前激活' : '切换分支'}
                </Button>
              ) : (
                <Button
                  variant="ghost"
                  size="sm"
                  disabled={updatingBranch}
                  onClick={() => onRestoreBranch(branch)}
                  className={SM_BTN}
                >
                  <ArchiveRestore className="h-3.5 w-3.5" aria-hidden="true" />
                  恢复分支
                </Button>
              )}
              {!isArchived && headId ? (
                <Button variant="ghost" size="sm" onClick={() => onForkFromMessage(headId)} className={SM_BTN}>
                  <GitBranchPlus className="h-3.5 w-3.5" aria-hidden="true" />
                  分叉
                </Button>
              ) : null}
              <Button
                variant="subtle"
                size="icon"
                aria-label={`重命名分支 ${branch.name}`}
                title="重命名分支"
                onClick={() => setRenameState({ branchId: branch.id, draft: branch.name })}
                className={ICON_BTN}
              >
                <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
              </Button>
              {!branch.is_default && !isArchived ? (
                <Button
                  variant="subtle"
                  size="icon"
                  aria-label={`归档分支 ${branch.name}`}
                  title="归档分支"
                  onClick={() => onRequestArchive(branch)}
                  className={cn(ICON_BTN, 'text-[var(--naro-text-muted)] hover:text-red-300')}
                >
                  <Archive className="h-3.5 w-3.5" aria-hidden="true" />
                </Button>
              ) : null}
            </div>
          </>
        )}
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-2.5">
      {activeBranches.map(renderBranchRow)}
      {archivedBranches.length > 0 ? (
        <div className="mt-1 flex flex-col gap-2">
          <span className="text-[11px] font-medium text-[var(--naro-text-muted)]">
            已归档分支（{archivedBranches.length}）
          </span>
          {archivedBranches.map(renderBranchRow)}
        </div>
      ) : null}
    </div>
  )
}
