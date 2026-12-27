import { Handle, type NodeProps, Position } from '@xyflow/react'
import { ArrowRightLeft, GitBranchPlus, RotateCcw, Sparkles, Terminal, User } from 'lucide-react'
import { createContext, type MouseEvent, memo, useContext } from 'react'
import { Button } from '@/components/primitives/Button'
import { Badge } from '@/components/primitives/Card'
import type { StoryDagNodeRole, StoryFlowNode } from '@/features/chat-workbench/dag/dagLayout'
import { cn } from '@/utils/cn'

/** 画布节点交互回调上下文，隔离布局纯数据与事件处理引用以保持节点记忆化稳定。 */
export interface StoryDagActionsContextValue {
  activeBranchId: string | null
  onSwitchBranch: (branchId: string) => void
  onForkFromNode: (messageId: string) => void
  onTruncateNode: (branchId: string, messageId: string) => void
}

const NOOP_ACTIONS: StoryDagActionsContextValue = {
  activeBranchId: null,
  onSwitchBranch: () => undefined,
  onForkFromNode: () => undefined,
  onTruncateNode: () => undefined,
}

/** 剧情 DAG 画布交互上下文。 */
export const StoryDagActionsContext = createContext<StoryDagActionsContextValue>(NOOP_ACTIONS)

const ROLE_META: Record<StoryDagNodeRole, { label: string; tone: 'amber' | 'neutral' | 'outline' }> = {
  user: { label: '玩家', tone: 'neutral' },
  assistant: { label: '角色', tone: 'amber' },
  system: { label: '系统', tone: 'outline' },
}

function RoleIcon({ role }: { role: StoryDagNodeRole }) {
  if (role === 'user') {
    return <User className="h-2.5 w-2.5" aria-hidden="true" />
  }
  if (role === 'assistant') {
    return <Sparkles className="h-2.5 w-2.5" aria-hidden="true" />
  }
  return <Terminal className="h-2.5 w-2.5" aria-hidden="true" />
}

function formatNodeTime(isoText: string): string {
  const timestamp = Date.parse(isoText)
  if (Number.isNaN(timestamp)) {
    return ''
  }
  const date = new Date(timestamp)
  const hh = String(date.getHours()).padStart(2, '0')
  const mm = String(date.getMinutes()).padStart(2, '0')
  return `${hh}:${mm}`
}

/**
 * 暗夜暖金剧情 DAG 自定义节点卡片（严格 `React.memo` 包裹）。
 *
 * 依据布局方向自适应 Top/Bottom 或 Left/Right 连接锚点，高亮当前激活分支节点，
 * 展示角色徽标、`HEAD` 叶节点标记、双行截断摘要及快捷分支操作按钮。
 */
export const StoryDagNode = memo(function StoryDagNode({ data, selected }: NodeProps<StoryFlowNode>) {
  const { activeBranchId, onSwitchBranch, onForkFromNode, onTruncateNode } = useContext(StoryDagActionsContext)

  const isHorizontal = data.direction === 'LR'
  const targetPosition = isHorizontal ? Position.Left : Position.Top
  const sourcePosition = isHorizontal ? Position.Right : Position.Bottom
  const roleMeta = ROLE_META[data.role]
  const primaryBranchName = data.branchNames[0] ?? ''
  const isCurrentOwnedBranch = Boolean(activeBranchId && data.branchId === activeBranchId)
  const truncateBranchId = data.isActiveBranch && activeBranchId ? activeBranchId : data.branchId
  const formattedTime = formatNodeTime(data.createdAt)

  const handleSwitchClick = (event: MouseEvent<HTMLButtonElement>) => {
    event.stopPropagation()
    onSwitchBranch(data.branchId)
  }

  const handleForkClick = (event: MouseEvent<HTMLButtonElement>) => {
    event.stopPropagation()
    onForkFromNode(data.messageId)
  }

  const handleTruncateClick = (event: MouseEvent<HTMLButtonElement>) => {
    event.stopPropagation()
    onTruncateNode(truncateBranchId, data.messageId)
  }

  const handleClass = cn('h-2! w-2! border! border-[#09090b]!', data.isActiveBranch ? 'bg-amber-400!' : 'bg-white/30!')

  return (
    <div
      data-testid={`dag-node-${data.messageId}`}
      className={cn(
        'group relative flex min-h-[82px] w-[224px] flex-col justify-between gap-1 rounded-xl border px-2.5 py-1.5',
        'transition-colors duration-150',
        data.isActiveBranch
          ? 'border-amber-400/50 bg-[#181612] shadow-[0_0_18px_rgba(245,158,11,0.14)]'
          : 'border-white/[0.1] bg-[#14141a] hover:border-white/[0.2]',
        selected && 'ring-1 ring-amber-300/75',
      )}
    >
      <Handle type="target" position={targetPosition} isConnectable={false} className={handleClass} />

      <div className="flex items-center justify-between gap-1.5">
        <div className="flex min-w-0 items-center gap-1">
          <Badge tone={roleMeta.tone} className="px-1.5 py-0 text-[10px]">
            <RoleIcon role={data.role} />
            {roleMeta.label}
          </Badge>
          {data.isBranchHead ? (
            <Badge tone="amber" className="px-1.5 py-0 text-[10px] tracking-wide">
              HEAD
            </Badge>
          ) : null}
          {data.status === 'aborted' ? (
            <Badge tone="outline" className="px-1 py-0 text-[9px] text-amber-300/80">
              中止
            </Badge>
          ) : null}
          {data.status === 'failed' ? (
            <Badge tone="danger" className="px-1 py-0 text-[9px]">
              失败
            </Badge>
          ) : null}
        </div>

        {formattedTime ? (
          <span className="shrink-0 text-[10px] tabular-nums text-[var(--naro-text-muted)]">{formattedTime}</span>
        ) : null}
      </div>

      <p className="m-0 line-clamp-2 text-[11px] leading-[1.35] text-[var(--naro-text-secondary)]">{data.preview}</p>

      <div className="flex items-center justify-between gap-1 pt-0.5">
        <span className="min-w-0 truncate text-[10px] text-[var(--naro-text-muted)]">
          {primaryBranchName ? `分支 · ${primaryBranchName}` : data.isActiveBranch ? '当前主路径' : '其他分支节点'}
        </span>

        <div className="nodrag nopan flex shrink-0 items-center gap-0.5">
          <Button
            variant="subtle"
            size="icon"
            aria-label="切换至此分支"
            title={isCurrentOwnedBranch ? '已在当前分支' : '切换至此分支'}
            disabled={isCurrentOwnedBranch}
            onClick={handleSwitchClick}
            className="h-5 w-5 rounded-md text-[var(--naro-text-secondary)] hover:text-amber-300"
          >
            <ArrowRightLeft className="h-3 w-3" aria-hidden="true" />
          </Button>
          <Button
            variant="subtle"
            size="icon"
            aria-label="从此分叉"
            title="从此分叉"
            onClick={handleForkClick}
            className="h-5 w-5 rounded-md text-[var(--naro-text-secondary)] hover:text-amber-300"
          >
            <GitBranchPlus className="h-3 w-3" aria-hidden="true" />
          </Button>
          {!data.isLeaf ? (
            <Button
              variant="subtle"
              size="icon"
              aria-label="回溯截断至此"
              title="回溯截断至此"
              onClick={handleTruncateClick}
              className="h-5 w-5 rounded-md text-[var(--naro-text-muted)] hover:text-red-300"
            >
              <RotateCcw className="h-3 w-3" aria-hidden="true" />
            </Button>
          ) : null}
        </div>
      </div>

      <Handle type="source" position={sourcePosition} isConnectable={false} className={handleClass} />
    </div>
  )
})
