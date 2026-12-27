import { Sparkles } from 'lucide-react'
import { AdaptiveSheet } from '@/components/primitives/AdaptiveSheet'
import { Button } from '@/components/primitives/Button'
import { ConfirmDialog } from '@/components/primitives/ConfirmDialog'
import { FieldLabel, Input } from '@/components/primitives/Input'

export interface WorkbenchMessageDialogsProps {
  forkTargetId: string | null
  forkName: string
  forking: boolean
  onChangeForkName: (name: string) => void
  onCloseFork: () => void
  onConfirmFork: () => Promise<void>
  truncateTargetId: string | null
  truncating: boolean
  onCloseTruncate: () => void
  onConfirmTruncate: () => Promise<void>
  deleteTargetId: string | null
  deleting: boolean
  onCloseDelete: () => void
  onConfirmDelete: () => Promise<void>
}

/** 对话工作台消息级分叉、回溯截断与删除确认弹窗组。 */
export function WorkbenchMessageDialogs({
  forkTargetId,
  forkName,
  forking,
  onChangeForkName,
  onCloseFork,
  onConfirmFork,
  truncateTargetId,
  truncating,
  onCloseTruncate,
  onConfirmTruncate,
  deleteTargetId,
  deleting,
  onCloseDelete,
  onConfirmDelete,
}: WorkbenchMessageDialogsProps) {
  return (
    <>
      <AdaptiveSheet
        open={Boolean(forkTargetId)}
        onOpenChange={(open) => {
          if (!open) onCloseFork()
        }}
        title="从当前节点分叉新剧情"
        description="将保留到该节点为止的全部祖先上下文，开启一条独立的平行剧情分支。"
        desktopVariant="modal"
        className="max-w-md"
      >
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-1.5">
            <FieldLabel htmlFor="fork-branch-name" required>
              新分支名称
            </FieldLabel>
            <Input
              id="fork-branch-name"
              value={forkName}
              maxLength={120}
              placeholder="例如：黑曜港隐藏线"
              onChange={(e) => onChangeForkName(e.target.value)}
            />
          </div>
          <div className="flex items-center justify-end gap-2">
            <Button variant="ghost" size="md" onClick={onCloseFork}>
              取消
            </Button>
            <Button
              variant="primary"
              size="md"
              loading={forking}
              onClick={() => {
                void onConfirmFork()
              }}
            >
              <Sparkles className="h-4 w-4" aria-hidden="true" />
              创建并切换
            </Button>
          </div>
        </div>
      </AdaptiveSheet>

      <ConfirmDialog
        open={Boolean(truncateTargetId)}
        onOpenChange={(open) => {
          if (!open) onCloseTruncate()
        }}
        title="确认回溯截断分支"
        description="将把当前分支的叶节点回退至此消息，并清理该分支上此后的独有消息（不会破坏被其他分支共享的祖先节点）。"
        confirmLabel="确认回溯"
        destructive
        loading={truncating}
        onConfirm={onConfirmTruncate}
      />

      <ConfirmDialog
        open={Boolean(deleteTargetId)}
        onOpenChange={(open) => {
          if (!open) onCloseDelete()
        }}
        title="删除该条消息"
        description="删除后该条消息将从当前对话视图中隐藏，且不可撤销。"
        confirmLabel="确认删除"
        destructive
        loading={deleting}
        onConfirm={onConfirmDelete}
      />
    </>
  )
}
