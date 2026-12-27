import { type Edge, MarkerType, type Node, Position } from '@xyflow/react'
import dagre from 'dagre'
import type { ApiSchema } from '@/types/api'

/** DAG 节点固定视觉宽度（像素），用于确定性排版与防抖动测量。 */
export const DAG_NODE_WIDTH = 224

/** DAG 节点固定视觉高度（像素），用于确定性排版与防抖动测量。 */
export const DAG_NODE_HEIGHT = 82

/** DAG 有向图排布方向：`TB` 为自上而下，`LR` 为自左而右。 */
export type DagLayoutDirection = 'TB' | 'LR'

/** 剧情节点消息角色枚举。 */
export type StoryDagNodeRole = ApiSchema<'DagNodeData'>['role']

/** 剧情节点消息状态枚举。 */
export type StoryDagNodeStatus = ApiSchema<'DagNodeData'>['status']

/** 自定义剧情 DAG 节点数据契约。 */
export interface StoryFlowNodeData extends Record<string, unknown> {
  messageId: string
  role: StoryDagNodeRole
  status: StoryDagNodeStatus
  preview: string
  branchId: string
  branchNames: string[]
  isActiveBranch: boolean
  isBranchHead: boolean
  isLeaf: boolean
  createdAt: string
  direction: DagLayoutDirection
}

/** 面向 `@xyflow/react` 的强类型剧情节点定义。 */
export type StoryFlowNode = Node<StoryFlowNodeData, 'storyDag'>

/** `layoutStoryDag` 纯函数返回的确定性布局结果。 */
export interface LayoutStoryDagResult {
  nodes: StoryFlowNode[]
  edges: Edge[]
}

const ACTIVE_EDGE_COLOR = '#f59e0b'
const FORK_INACTIVE_EDGE_COLOR = 'rgba(245, 158, 11, 0.52)'
const INACTIVE_EDGE_COLOR = 'rgba(255,255,255,0.18)'

function normalizePreview(summary?: string): string {
  const trimmed = (summary ?? '').trim()
  return trimmed.length > 0 ? trimmed : '（暂无消息摘要）'
}

function resolveActiveNodeIds(dag: ApiSchema<'StoryDagData'>): Set<string> {
  const activeIds = new Set<string>()
  const rawNodes = dag.nodes ?? []
  for (const node of rawNodes) {
    if (node.is_active_branch) {
      activeIds.add(node.id)
    }
  }
  return activeIds
}

function buildEdgeStyle(isActiveEdge: boolean, isForkEdge: boolean): Edge['style'] {
  if (isActiveEdge) {
    return isForkEdge
      ? { stroke: ACTIVE_EDGE_COLOR, strokeWidth: 2.2, strokeDasharray: '6 3' }
      : { stroke: ACTIVE_EDGE_COLOR, strokeWidth: 2.2 }
  }
  if (isForkEdge) {
    return { stroke: FORK_INACTIVE_EDGE_COLOR, strokeWidth: 1.6, strokeDasharray: '5 4' }
  }
  return { stroke: INACTIVE_EDGE_COLOR, strokeWidth: 1.4 }
}

/**
 * 基于 `dagre` 的纯函数剧情 DAG 确定性排版引擎。
 *
 * 严格保持引用不可变，不突变输入 `dag` 及其嵌套数组；
 * 激活分支路径边以暖琥珀金（`#f59e0b`, `strokeWidth: 2.2`）高亮，分叉边附加虚线标识，
 * 非激活分支边采用低饱和中性细线。
 */
export function layoutStoryDag(
  dag: ApiSchema<'StoryDagData'>,
  direction: DagLayoutDirection = 'TB',
): LayoutStoryDagResult {
  const rawNodes = dag.nodes ?? []
  const rawEdges = dag.edges ?? []
  if (rawNodes.length === 0) {
    return { nodes: [], edges: [] }
  }

  const graph = new dagre.graphlib.Graph()
  graph.setDefaultEdgeLabel(() => ({}))
  graph.setGraph({
    rankdir: direction,
    nodesep: direction === 'LR' ? 32 : 40,
    ranksep: direction === 'LR' ? 68 : 60,
    marginx: 20,
    marginy: 20,
  })

  const nodeIdSet = new Set<string>()
  for (const rawNode of rawNodes) {
    nodeIdSet.add(rawNode.id)
    graph.setNode(rawNode.id, {
      width: DAG_NODE_WIDTH,
      height: DAG_NODE_HEIGHT,
    })
  }

  const validEdges: ApiSchema<'DagEdgeData'>[] = []
  for (const rawEdge of rawEdges) {
    if (nodeIdSet.has(rawEdge.source) && nodeIdSet.has(rawEdge.target)) {
      validEdges.push(rawEdge)
      graph.setEdge(rawEdge.source, rawEdge.target)
    }
  }

  dagre.layout(graph)

  const sourcePosition = direction === 'LR' ? Position.Right : Position.Bottom
  const targetPosition = direction === 'LR' ? Position.Left : Position.Top
  const activeNodeIds = resolveActiveNodeIds(dag)

  const nodes: StoryFlowNode[] = rawNodes.map((rawNode) => {
    const positioned = graph.node(rawNode.id) as { x: number; y: number } | undefined
    const x = positioned ? Math.round(positioned.x - DAG_NODE_WIDTH / 2) : 0
    const y = positioned ? Math.round(positioned.y - DAG_NODE_HEIGHT / 2) : 0

    return {
      id: rawNode.id,
      type: 'storyDag',
      position: { x, y },
      initialWidth: DAG_NODE_WIDTH,
      initialHeight: DAG_NODE_HEIGHT,
      sourcePosition,
      targetPosition,
      data: {
        messageId: rawNode.id,
        role: rawNode.role,
        status: rawNode.status,
        preview: normalizePreview(rawNode.summary),
        branchId: rawNode.branch_id,
        branchNames: [...(rawNode.branch_names ?? [])],
        isActiveBranch: Boolean(rawNode.is_active_branch),
        isBranchHead: Boolean(rawNode.is_branch_head),
        isLeaf: Boolean(rawNode.is_leaf),
        createdAt: rawNode.created_at,
        direction,
      },
    }
  })

  const edges: Edge[] = validEdges.map((rawEdge) => {
    const isActiveEdge =
      activeNodeIds.size > 0
        ? activeNodeIds.has(rawEdge.source) && activeNodeIds.has(rawEdge.target)
        : Boolean(dag.active_branch_id && rawEdge.branch_id === dag.active_branch_id)
    const isForkEdge = Boolean(rawEdge.is_fork_edge)
    const strokeColor = isActiveEdge ? ACTIVE_EDGE_COLOR : isForkEdge ? FORK_INACTIVE_EDGE_COLOR : INACTIVE_EDGE_COLOR

    return {
      id: rawEdge.id,
      source: rawEdge.source,
      target: rawEdge.target,
      type: 'smoothstep',
      animated: false,
      style: buildEdgeStyle(isActiveEdge, isForkEdge),
      markerEnd: {
        type: MarkerType.ArrowClosed,
        width: 13,
        height: 13,
        color: strokeColor,
      },
      data: {
        branchId: rawEdge.branch_id,
        isForkEdge,
        isActiveEdge,
      },
    }
  })

  return { nodes, edges }
}
