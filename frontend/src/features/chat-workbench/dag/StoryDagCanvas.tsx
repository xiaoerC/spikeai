import {
  Background,
  BackgroundVariant,
  MiniMap,
  type NodeMouseHandler,
  type NodeTypes,
  Panel,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import {
  ArrowDownUp,
  ArrowLeftRight,
  ArrowRightLeft,
  Crosshair,
  GitBranch,
  GitBranchPlus,
  Maximize2,
  RotateCcw,
  ZoomIn,
  ZoomOut,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState } from '@/components/primitives/Card'
import {
  DAG_NODE_HEIGHT,
  DAG_NODE_WIDTH,
  type DagLayoutDirection,
  layoutStoryDag,
  type StoryFlowNode,
} from '@/features/chat-workbench/dag/dagLayout'
import { StoryDagActionsContext, StoryDagNode } from '@/features/chat-workbench/dag/StoryDagNode'
import type { ApiSchema } from '@/types/api'

/** 顶层稳定节点类型映射表，防止 React Flow 重建整图。 */
const STORY_DAG_NODE_TYPES: NodeTypes = {
  storyDag: StoryDagNode,
}

const LARGE_GRAPH_THRESHOLD = 50
const FIT_VIEW_OPTIONS = { padding: 0.18, duration: 220 }
const PRO_OPTIONS = { hideAttribution: true }

export interface StoryDagCanvasProps {
  dag: ApiSchema<'StoryDagData'>
  onSwitchBranch: (branchId: string) => void
  onForkFromNode: (messageId: string) => void
  onTruncateNode: (branchId: string, messageId: string) => void
}

function resolveMiniMapNodeColor(node: StoryFlowNode): string {
  return node.data.isActiveBranch ? '#f59e0b' : 'rgba(255, 255, 255, 0.28)'
}

interface CanvasToolbarProps {
  direction: DagLayoutDirection
  canFocusHead: boolean
  onToggleDirection: () => void
  onZoomIn: () => void
  onZoomOut: () => void
  onFitView: () => void
  onFocusHead: () => void
}

function CanvasToolbar({
  direction,
  canFocusHead,
  onToggleDirection,
  onZoomIn,
  onZoomOut,
  onFitView,
  onFocusHead,
}: CanvasToolbarProps) {
  return (
    <div className="flex items-center gap-1 rounded-xl border border-white/[0.1] bg-[#0e0e13]/90 p-1 backdrop-blur-md">
      <Button
        variant="subtle"
        size="sm"
        aria-label={direction === 'TB' ? '切换为横向布局' : '切换为纵向布局'}
        title={direction === 'TB' ? '当前纵向 TB，点击切换横向 LR' : '当前横向 LR，点击切换纵向 TB'}
        onClick={onToggleDirection}
        className="h-7 px-2 text-[11px]"
      >
        {direction === 'TB' ? (
          <ArrowDownUp className="h-3.5 w-3.5" aria-hidden="true" />
        ) : (
          <ArrowLeftRight className="h-3.5 w-3.5" aria-hidden="true" />
        )}
        {direction === 'TB' ? '纵向' : '横向'}
      </Button>
      <Button
        variant="subtle"
        size="icon"
        aria-label="放大画布"
        title="放大画布"
        onClick={onZoomIn}
        className="h-7 w-7 rounded-lg"
      >
        <ZoomIn className="h-3.5 w-3.5" aria-hidden="true" />
      </Button>
      <Button
        variant="subtle"
        size="icon"
        aria-label="缩小画布"
        title="缩小画布"
        onClick={onZoomOut}
        className="h-7 w-7 rounded-lg"
      >
        <ZoomOut className="h-3.5 w-3.5" aria-hidden="true" />
      </Button>
      <Button
        variant="subtle"
        size="icon"
        aria-label="适配画布视图"
        title="适配全部节点"
        onClick={onFitView}
        className="h-7 w-7 rounded-lg"
      >
        <Maximize2 className="h-3.5 w-3.5" aria-hidden="true" />
      </Button>
      <Button
        variant="subtle"
        size="icon"
        aria-label="定位当前分支叶节点"
        title="定位当前分支叶节点"
        disabled={!canFocusHead}
        onClick={onFocusHead}
        className="h-7 w-7 rounded-lg text-amber-300"
      >
        <Crosshair className="h-3.5 w-3.5" aria-hidden="true" />
      </Button>
    </div>
  )
}

interface SelectedNodeBarProps {
  node: StoryFlowNode
  activeBranchId: string | null
  onSwitchBranch: (branchId: string) => void
  onForkFromNode: (messageId: string) => void
  onTruncateNode: (branchId: string, messageId: string) => void
}

function SelectedNodeBar({
  node,
  activeBranchId,
  onSwitchBranch,
  onForkFromNode,
  onTruncateNode,
}: SelectedNodeBarProps) {
  const truncateBranchId = node.data.isActiveBranch && activeBranchId ? activeBranchId : node.data.branchId
  const isCurrentOwned = Boolean(activeBranchId && node.data.branchId === activeBranchId)

  return (
    <div className="flex flex-col gap-2 rounded-xl border border-amber-400/25 bg-[#151412] px-3 py-2.5">
      <div className="flex items-start justify-between gap-2">
        <p className="m-0 line-clamp-2 text-xs leading-relaxed text-[var(--naro-text)]">{node.data.preview}</p>
        {node.data.isBranchHead ? (
          <Badge tone="amber" className="shrink-0 text-[10px]">
            HEAD
          </Badge>
        ) : null}
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        <Button
          variant="ghost"
          size="sm"
          disabled={isCurrentOwned}
          onClick={() => onSwitchBranch(node.data.branchId)}
          className="h-7 px-2.5 text-xs"
        >
          <ArrowRightLeft className="h-3.5 w-3.5" aria-hidden="true" />
          切换至此分支
        </Button>
        <Button
          variant="amber"
          size="sm"
          onClick={() => onForkFromNode(node.data.messageId)}
          className="h-7 px-2.5 text-xs"
        >
          <GitBranchPlus className="h-3.5 w-3.5" aria-hidden="true" />
          从此分叉
        </Button>
        <Button
          variant="danger"
          size="sm"
          onClick={() => onTruncateNode(truncateBranchId, node.data.messageId)}
          className="h-7 px-2.5 text-xs"
        >
          <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
          回溯截断至此
        </Button>
      </div>
    </div>
  )
}

function StoryDagCanvasInner({ dag, onSwitchBranch, onForkFromNode, onTruncateNode }: StoryDagCanvasProps) {
  const { fitView, setCenter, zoomIn, zoomOut } = useReactFlow<StoryFlowNode>()
  const containerRef = useRef<HTMLDivElement | null>(null)
  const [direction, setDirection] = useState<DagLayoutDirection>('TB')
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null)

  const { nodes, edges } = useMemo(() => layoutStoryDag(dag, direction), [dag, direction])
  const onlyRenderVisibleElements = nodes.length > LARGE_GRAPH_THRESHOLD
  const activeBranchId = dag.active_branch_id ?? null

  const topologySignature = useMemo(
    () => `${direction}|${activeBranchId ?? ''}|${nodes.map((node) => node.id).join(',')}`,
    [activeBranchId, direction, nodes],
  )

  const activeHeadNode = useMemo(
    () => nodes.find((node) => node.data.isActiveBranch && node.data.isBranchHead) ?? nodes.at(-1) ?? null,
    [nodes],
  )

  const selectedNode = useMemo(
    () => (selectedNodeId ? (nodes.find((node) => node.id === selectedNodeId) ?? null) : null),
    [nodes, selectedNodeId],
  )

  const actionsContextValue = useMemo(
    () => ({ activeBranchId, onSwitchBranch, onForkFromNode, onTruncateNode }),
    [activeBranchId, onSwitchBranch, onForkFromNode, onTruncateNode],
  )

  useEffect(() => {
    if (!topologySignature || nodes.length === 0) return undefined
    const timer = window.setTimeout(() => void fitView(FIT_VIEW_OPTIONS), 40)
    return () => window.clearTimeout(timer)
  }, [fitView, nodes.length, topologySignature])

  useEffect(() => {
    const element = containerRef.current
    if (!element || typeof ResizeObserver === 'undefined' || nodes.length === 0) return undefined
    let lastWidth = element.clientWidth
    let lastHeight = element.clientHeight
    const observer = new ResizeObserver((entries) => {
      const entry = entries[0]
      if (!entry) return
      const nextWidth = Math.round(entry.contentRect.width)
      const nextHeight = Math.round(entry.contentRect.height)
      if (nextWidth > 0 && nextHeight > 0 && (nextWidth !== lastWidth || nextHeight !== lastHeight)) {
        lastWidth = nextWidth
        lastHeight = nextHeight
        void fitView(FIT_VIEW_OPTIONS)
      }
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [fitView, nodes.length])

  const handleToggleDirection = useCallback(() => setDirection((prev) => (prev === 'TB' ? 'LR' : 'TB')), [])
  const handleNodeClick: NodeMouseHandler<StoryFlowNode> = useCallback((_event, node) => setSelectedNodeId(node.id), [])
  const handlePaneClick = useCallback(() => setSelectedNodeId(null), [])
  const handleFocusActiveHead = useCallback(() => {
    if (!activeHeadNode) return
    void setCenter(activeHeadNode.position.x + DAG_NODE_WIDTH / 2, activeHeadNode.position.y + DAG_NODE_HEIGHT / 2, {
      zoom: 1,
      duration: 260,
    })
  }, [activeHeadNode, setCenter])

  if (nodes.length === 0) {
    return (
      <EmptyState
        icon={<GitBranch className="h-5 w-5" aria-hidden="true" />}
        title="当前会话尚未形成剧情分支节点"
        description="开始对话后，每条消息将自动汇入交互式 DAG 拓扑图，支持任意节点分叉与回溯。"
        className="min-h-[320px]"
      />
    )
  }

  return (
    <StoryDagActionsContext.Provider value={actionsContextValue}>
      <div className="flex flex-col gap-2.5">
        <div
          ref={containerRef}
          data-testid="story-dag-canvas"
          className="relative h-[420px] min-h-[320px] w-full overflow-hidden rounded-2xl border border-white/[0.08] bg-[var(--naro-surface)]"
        >
          <ReactFlow<StoryFlowNode>
            nodes={nodes}
            edges={edges}
            nodeTypes={STORY_DAG_NODE_TYPES}
            colorMode="dark"
            fitView
            fitViewOptions={FIT_VIEW_OPTIONS}
            minZoom={0.25}
            maxZoom={1.75}
            nodesDraggable={false}
            nodesConnectable={false}
            elementsSelectable
            onlyRenderVisibleElements={onlyRenderVisibleElements}
            proOptions={PRO_OPTIONS}
            onNodeClick={handleNodeClick}
            onPaneClick={handlePaneClick}
          >
            <Background variant={BackgroundVariant.Dots} color="rgba(255,255,255,0.1)" gap={18} size={1} />

            {nodes.length > 10 ? (
              <MiniMap<StoryFlowNode>
                pannable
                zoomable
                bgColor="#0c0c10"
                maskColor="rgba(9, 9, 11, 0.72)"
                nodeColor={resolveMiniMapNodeColor}
                className="rounded-xl! border! border-white/[0.1]! shadow-lg!"
              />
            ) : null}

            <Panel position="top-left">
              <div className="flex items-center gap-1.5 rounded-xl border border-white/[0.1] bg-[#0e0e13]/90 px-2.5 py-1.5 backdrop-blur-md">
                <span className="h-2 w-2 rounded-full bg-amber-400" aria-hidden="true" />
                <span className="text-[11px] font-medium tabular-nums text-[var(--naro-text-secondary)]">
                  {nodes.length} 节点 · {edges.length} 连线
                </span>
                {onlyRenderVisibleElements ? (
                  <Badge tone="outline" className="px-1.5 py-0 text-[10px]">
                    视口裁剪
                  </Badge>
                ) : null}
              </div>
            </Panel>

            <Panel position="top-right">
              <CanvasToolbar
                direction={direction}
                canFocusHead={Boolean(activeHeadNode)}
                onToggleDirection={handleToggleDirection}
                onZoomIn={() => void zoomIn({ duration: 180 })}
                onZoomOut={() => void zoomOut({ duration: 180 })}
                onFitView={() => void fitView(FIT_VIEW_OPTIONS)}
                onFocusHead={handleFocusActiveHead}
              />
            </Panel>
          </ReactFlow>
        </div>

        {selectedNode ? (
          <SelectedNodeBar
            node={selectedNode}
            activeBranchId={activeBranchId}
            onSwitchBranch={onSwitchBranch}
            onForkFromNode={onForkFromNode}
            onTruncateNode={onTruncateNode}
          />
        ) : null}
      </div>
    </StoryDagActionsContext.Provider>
  )
}

/**
 * 基于 `@xyflow/react` 与 `dagre` 的交互式剧情分支 DAG 拓扑画布。
 *
 * 仅消费服务端 `StoryDagData` 拓扑结构，严禁订阅流式打字机瞬态文本；
 * 节点超过 50 个自动启用 `onlyRenderVisibleElements`，容器具备确定高度并监听尺寸变化自动适配。
 */
export function StoryDagCanvas(props: StoryDagCanvasProps) {
  return (
    <ReactFlowProvider>
      <StoryDagCanvasInner {...props} />
    </ReactFlowProvider>
  )
}
