import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { Position } from '@xyflow/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { BranchManagerPanel } from '@/features/chat-workbench/dag/BranchManagerPanel'
import { DAG_NODE_HEIGHT, DAG_NODE_WIDTH, layoutStoryDag } from '@/features/chat-workbench/dag/dagLayout'
import { StoryDagCanvas } from '@/features/chat-workbench/dag/StoryDagCanvas'
import type { ApiSchema } from '@/types/api'

const mockFetchSessionTree = vi.fn()
const mockSwitchSessionBranch = vi.fn()
const mockForkSessionBranch = vi.fn()
const mockTruncateSessionBranch = vi.fn()
const mockUpdateSessionBranch = vi.fn()
const mockToastSuccess = vi.fn()
const mockToastError = vi.fn()

vi.mock('@/services/chatWorkbenchApi', () => ({
  fetchSessionTree: (...args: unknown[]) => mockFetchSessionTree(...args),
  switchSessionBranch: (...args: unknown[]) => mockSwitchSessionBranch(...args),
  forkSessionBranch: (...args: unknown[]) => mockForkSessionBranch(...args),
  truncateSessionBranch: (...args: unknown[]) => mockTruncateSessionBranch(...args),
  updateSessionBranch: (...args: unknown[]) => mockUpdateSessionBranch(...args),
}))

vi.mock('sonner', () => ({
  toast: {
    success: (...args: unknown[]) => mockToastSuccess(...args),
    error: (...args: unknown[]) => mockToastError(...args),
  },
}))

const SESSION_ID = '11111111-1111-4111-8111-111111111111'
const MAIN_BRANCH_ID = '22222222-2222-4222-8222-222222222222'
const ALT_BRANCH_ID = '33333333-3333-4333-8333-333333333333'
const FORKED_BRANCH_ID = '44444444-4444-4444-8444-444444444444'

function createSampleDag(): ApiSchema<'StoryDagData'> {
  return {
    session_id: SESSION_ID,
    active_branch_id: MAIN_BRANCH_ID,
    branches: [
      {
        id: MAIN_BRANCH_ID,
        session_id: SESSION_ID,
        name: '默认主线',
        parent_branch_id: null,
        fork_message_id: null,
        head_message_id: 'msg-3',
        is_default: true,
        status: 'active',
        created_at: '2026-03-01T10:00:00Z',
        updated_at: '2026-03-01T10:05:00Z',
      },
      {
        id: ALT_BRANCH_ID,
        session_id: SESSION_ID,
        name: '潜入暗巷线',
        parent_branch_id: MAIN_BRANCH_ID,
        fork_message_id: 'msg-2',
        head_message_id: 'msg-5',
        is_default: false,
        status: 'active',
        created_at: '2026-03-01T10:06:00Z',
        updated_at: '2026-03-01T10:09:00Z',
      },
    ],
    nodes: [
      {
        id: 'msg-1',
        parent_id: null,
        branch_id: MAIN_BRANCH_ID,
        role: 'assistant',
        summary: '霓虹雨夜下，钟楼大厅的青铜门缓缓开启。',
        status: 'completed',
        is_leaf: false,
        is_active_branch: true,
        is_branch_head: false,
        branch_names: [],
        created_at: '2026-03-01T10:00:00Z',
      },
      {
        id: 'msg-2',
        parent_id: 'msg-1',
        branch_id: MAIN_BRANCH_ID,
        role: 'user',
        summary: '我推开门，举起提灯照亮大厅中央的石碑。',
        status: 'completed',
        is_leaf: false,
        is_active_branch: true,
        is_branch_head: false,
        branch_names: [],
        created_at: '2026-03-01T10:01:00Z',
      },
      {
        id: 'msg-3',
        parent_id: 'msg-2',
        branch_id: MAIN_BRANCH_ID,
        role: 'assistant',
        summary: '石碑上的铭文泛起暖金色微光，指向地下密室。',
        status: 'completed',
        is_leaf: true,
        is_active_branch: true,
        is_branch_head: true,
        branch_names: ['默认主线'],
        created_at: '2026-03-01T10:02:00Z',
      },
      {
        id: 'msg-4',
        parent_id: 'msg-2',
        branch_id: ALT_BRANCH_ID,
        role: 'user',
        summary: '转身退入左侧暗巷，观察跟踪者的动向。',
        status: 'completed',
        is_leaf: false,
        is_active_branch: false,
        is_branch_head: false,
        branch_names: [],
        created_at: '2026-03-01T10:06:00Z',
      },
      {
        id: 'msg-5',
        parent_id: 'msg-4',
        branch_id: ALT_BRANCH_ID,
        role: 'assistant',
        summary: '暗巷深处传来机械齿轮的轻响，有人抢先一步。',
        status: 'completed',
        is_leaf: true,
        is_active_branch: false,
        is_branch_head: true,
        branch_names: ['潜入暗巷线'],
        created_at: '2026-03-01T10:07:00Z',
      },
    ],
    edges: [
      { id: 'msg-1->msg-2', source: 'msg-1', target: 'msg-2', branch_id: MAIN_BRANCH_ID, is_fork_edge: false },
      { id: 'msg-2->msg-3', source: 'msg-2', target: 'msg-3', branch_id: MAIN_BRANCH_ID, is_fork_edge: true },
      { id: 'msg-2->msg-4', source: 'msg-2', target: 'msg-4', branch_id: ALT_BRANCH_ID, is_fork_edge: true },
      { id: 'msg-4->msg-5', source: 'msg-4', target: 'msg-5', branch_id: ALT_BRANCH_ID, is_fork_edge: false },
    ],
  }
}

function mockDesktopMatchMedia() {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    configurable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: query.includes('min-width: 768px'),
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  })
}

function renderPanel(onBranchChanged?: (branchId: string) => void) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <BranchManagerPanel sessionId={SESSION_ID} onBranchChanged={onBranchChanged} />
    </QueryClientProvider>,
  )
}

describe('layoutStoryDag', () => {
  it('空图输入安全返回空节点与空边集合', () => {
    const emptyDag: ApiSchema<'StoryDagData'> = {
      session_id: SESSION_ID,
      active_branch_id: null,
      nodes: [],
      edges: [],
      branches: [],
    }
    expect(layoutStoryDag(emptyDag)).toEqual({ nodes: [], edges: [] })
  })

  it('TB 与 LR 方向计算确定性坐标且不突变原始入参', () => {
    const dag = createSampleDag()
    const snapshot = JSON.stringify(dag)

    // 深度冻结节点数组与节点字段，确保纯函数无任何原位突变
    Object.freeze(dag)
    Object.freeze(dag.nodes)
    Object.freeze(dag.edges)
    for (const node of dag.nodes ?? []) {
      Object.freeze(node.branch_names)
      Object.freeze(node)
    }

    const tbFirst = layoutStoryDag(dag, 'TB')
    const tbSecond = layoutStoryDag(dag, 'TB')
    expect(tbFirst).toEqual(tbSecond)
    expect(JSON.stringify(dag)).toBe(snapshot)

    const byIdTb = new Map(tbFirst.nodes.map((node) => [node.id, node]))
    const msg1Tb = byIdTb.get('msg-1')
    const msg2Tb = byIdTb.get('msg-2')
    const msg3Tb = byIdTb.get('msg-3')
    const msg4Tb = byIdTb.get('msg-4')
    expect(msg1Tb).toBeDefined()
    expect(msg2Tb).toBeDefined()
    expect(msg3Tb).toBeDefined()
    expect(msg4Tb).toBeDefined()

    expect(msg1Tb!.sourcePosition).toBe(Position.Bottom)
    expect(msg1Tb!.targetPosition).toBe(Position.Top)
    expect(msg1Tb!.position.y).toBeLessThan(msg2Tb!.position.y)
    expect(msg2Tb!.position.y).toBeLessThan(msg3Tb!.position.y)
    expect(Math.abs(msg3Tb!.position.x - msg4Tb!.position.x)).toBeGreaterThanOrEqual(DAG_NODE_WIDTH)

    const lrLayout = layoutStoryDag(dag, 'LR')
    const byIdLr = new Map(lrLayout.nodes.map((node) => [node.id, node]))
    const msg1Lr = byIdLr.get('msg-1')!
    const msg2Lr = byIdLr.get('msg-2')!
    const msg3Lr = byIdLr.get('msg-3')!
    const msg4Lr = byIdLr.get('msg-4')!

    expect(msg1Lr.sourcePosition).toBe(Position.Right)
    expect(msg1Lr.targetPosition).toBe(Position.Left)
    expect(msg1Lr.position.x).toBeLessThan(msg2Lr.position.x)
    expect(msg2Lr.position.x).toBeLessThan(msg3Lr.position.x)
    expect(Math.abs(msg3Lr.position.y - msg4Lr.position.y)).toBeGreaterThanOrEqual(DAG_NODE_HEIGHT)
  })

  it('按激活路径暖琥珀金高亮、分叉虚线与非激活中性细线着色边', () => {
    const { edges } = layoutStoryDag(createSampleDag(), 'TB')
    const edgeById = new Map(edges.map((edge) => [edge.id, edge]))

    const activeMainEdge = edgeById.get('msg-1->msg-2')!
    expect(activeMainEdge.animated).toBe(false)
    expect(activeMainEdge.style?.stroke).toBe('#f59e0b')
    expect(activeMainEdge.style?.strokeWidth).toBe(2.2)
    expect(activeMainEdge.style?.strokeDasharray).toBeUndefined()

    const activeForkEdge = edgeById.get('msg-2->msg-3')!
    expect(activeForkEdge.animated).toBe(false)
    expect(activeForkEdge.style?.stroke).toBe('#f59e0b')
    expect(activeForkEdge.style?.strokeWidth).toBe(2.2)
    expect(activeForkEdge.style?.strokeDasharray).toBeTruthy()

    const inactiveForkEdge = edgeById.get('msg-2->msg-4')!
    expect(inactiveForkEdge.animated).toBe(false)
    expect(inactiveForkEdge.style?.strokeDasharray).toBeTruthy()

    const inactiveNormalEdge = edgeById.get('msg-4->msg-5')!
    expect(inactiveNormalEdge.animated).toBe(false)
    expect(inactiveNormalEdge.style?.stroke).toBe('rgba(255,255,255,0.18)')
  })
})

describe('StoryDagCanvas', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockDesktopMatchMedia()
  })

  afterEach(() => {
    cleanup()
  })

  it('无节点时渲染空态提示，节点超过 50 个时启用视口裁剪标记', () => {
    const { unmount } = render(
      <StoryDagCanvas
        dag={{ session_id: SESSION_ID, active_branch_id: null, nodes: [], edges: [], branches: [] }}
        onSwitchBranch={vi.fn()}
        onForkFromNode={vi.fn()}
        onTruncateNode={vi.fn()}
      />,
    )
    expect(screen.getByText('当前会话尚未形成剧情分支节点')).toBeTruthy()
    unmount()

    const largeNodes: ApiSchema<'DagNodeData'>[] = Array.from({ length: 52 }, (_, idx) => ({
      id: `n-${idx}`,
      parent_id: idx === 0 ? null : `n-${idx - 1}`,
      branch_id: MAIN_BRANCH_ID,
      role: idx % 2 === 0 ? 'assistant' : 'user',
      summary: `节点摘要 ${idx}`,
      status: 'completed',
      is_leaf: idx === 51,
      is_active_branch: true,
      is_branch_head: idx === 51,
      branch_names: idx === 51 ? ['默认主线'] : [],
      created_at: '2026-03-01T10:00:00Z',
    }))
    const largeEdges: ApiSchema<'DagEdgeData'>[] = largeNodes.slice(1).map((node, idx) => ({
      id: `n-${idx}->${node.id}`,
      source: `n-${idx}`,
      target: node.id,
      branch_id: MAIN_BRANCH_ID,
      is_fork_edge: false,
    }))

    render(
      <StoryDagCanvas
        dag={{
          session_id: SESSION_ID,
          active_branch_id: MAIN_BRANCH_ID,
          nodes: largeNodes,
          edges: largeEdges,
          branches: [],
        }}
        onSwitchBranch={vi.fn()}
        onForkFromNode={vi.fn()}
        onTruncateNode={vi.fn()}
      />,
    )

    expect(screen.getByText('52 节点 · 51 连线')).toBeTruthy()
    expect(screen.getByText('视口裁剪')).toBeTruthy()
  })
})

describe('BranchManagerPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockDesktopMatchMedia()
    mockFetchSessionTree.mockResolvedValue(createSampleDag())
  })

  afterEach(() => {
    cleanup()
  })

  it('渲染分支清单并点击切换分支调用 switchSessionBranch 与 onBranchChanged', async () => {
    const onBranchChanged = vi.fn()
    mockSwitchSessionBranch.mockResolvedValue({
      id: ALT_BRANCH_ID,
      session_id: SESSION_ID,
      name: '潜入暗巷线',
      is_default: false,
      status: 'active',
      created_at: '2026-03-01T10:06:00Z',
      updated_at: '2026-03-01T10:10:00Z',
    })

    renderPanel(onBranchChanged)

    const listTab = await screen.findByRole('button', { name: /分支列表/ })
    fireEvent.click(listTab)

    const altCard = await screen.findByTestId(`branch-item-${ALT_BRANCH_ID}`)
    expect(within(altCard).getByText('潜入暗巷线')).toBeTruthy()
    expect(screen.getByTestId(`branch-item-${MAIN_BRANCH_ID}`)).toBeTruthy()

    const switchBtn = within(altCard).getByRole('button', { name: '切换分支' })
    fireEvent.click(switchBtn)

    await waitFor(() => {
      expect(mockSwitchSessionBranch).toHaveBeenCalledWith(SESSION_ID, ALT_BRANCH_ID)
      expect(onBranchChanged).toHaveBeenCalledWith(ALT_BRANCH_ID)
      expect(mockToastSuccess).toHaveBeenCalledWith('已切换至分支「潜入暗巷线」')
    })
  })

  it('从分支列表发起分叉填写名称后调用 forkSessionBranch 并回调新分支 ID', async () => {
    const onBranchChanged = vi.fn()
    mockForkSessionBranch.mockResolvedValue({
      id: FORKED_BRANCH_ID,
      session_id: SESSION_ID,
      name: '地下密室真结局',
      parent_branch_id: MAIN_BRANCH_ID,
      fork_message_id: 'msg-3',
      head_message_id: 'msg-3',
      is_default: false,
      status: 'active',
      created_at: '2026-03-01T10:12:00Z',
      updated_at: '2026-03-01T10:12:00Z',
    })

    renderPanel(onBranchChanged)

    fireEvent.click(await screen.findByRole('button', { name: /分支列表/ }))
    const mainCard = await screen.findByTestId(`branch-item-${MAIN_BRANCH_ID}`)
    fireEvent.click(within(mainCard).getByRole('button', { name: /分叉/ }))

    const nameInput = await screen.findByLabelText(/新分支名称/)
    fireEvent.change(nameInput, { target: { value: '地下密室真结局' } })
    fireEvent.click(screen.getByRole('button', { name: /创建并切换/ }))

    await waitFor(() => {
      expect(mockForkSessionBranch).toHaveBeenCalledWith(SESSION_ID, {
        from_message_id: 'msg-3',
        name: '地下密室真结局',
        switch_to_new: true,
      })
      expect(onBranchChanged).toHaveBeenCalledWith(FORKED_BRANCH_ID)
      expect(mockToastSuccess).toHaveBeenCalledWith('已创建并切换至新分支「地下密室真结局」')
    })
  })

  it('在画布节点触发回溯截断时经 ConfirmDialog 确认并调用 truncateSessionBranch', async () => {
    const onBranchChanged = vi.fn()
    mockTruncateSessionBranch.mockResolvedValue({
      branch: {
        id: MAIN_BRANCH_ID,
        session_id: SESSION_ID,
        name: '默认主线',
        head_message_id: 'msg-2',
        is_default: true,
        status: 'active',
        created_at: '2026-03-01T10:00:00Z',
        updated_at: '2026-03-01T10:15:00Z',
      },
      deleted_count: 1,
      deleted_message_ids: ['msg-3'],
    })

    renderPanel(onBranchChanged)

    const nodeCard = await screen.findByTestId('dag-node-msg-2')
    const truncateBtn = within(nodeCard).getByRole('button', { name: '回溯截断至此' })
    fireEvent.click(truncateBtn)

    await waitFor(() => {
      expect(screen.getByText('确认回溯截断分支')).toBeTruthy()
      expect(screen.getByText(/不会破坏跨分支共享祖先/)).toBeTruthy()
    })

    fireEvent.click(screen.getByRole('button', { name: '确认回溯截断' }))

    await waitFor(() => {
      expect(mockTruncateSessionBranch).toHaveBeenCalledWith(SESSION_ID, MAIN_BRANCH_ID, {
        keep_until_message_id: 'msg-2',
      })
      expect(onBranchChanged).toHaveBeenCalledWith(MAIN_BRANCH_ID)
      expect(mockToastSuccess).toHaveBeenCalledWith('已回溯截断分支，移除 1 条独占后续消息')
    })
  })

  it('支持分支内联重命名与非主线分支归档确认，主线分支不展示归档按钮', async () => {
    mockUpdateSessionBranch.mockResolvedValue({
      id: ALT_BRANCH_ID,
      session_id: SESSION_ID,
      name: '暗巷潜行终章',
      is_default: false,
      status: 'active',
      created_at: '2026-03-01T10:06:00Z',
      updated_at: '2026-03-01T10:20:00Z',
    })

    renderPanel()
    fireEvent.click(await screen.findByRole('button', { name: /分支列表/ }))

    const mainCard = await screen.findByTestId(`branch-item-${MAIN_BRANCH_ID}`)
    expect(within(mainCard).queryByRole('button', { name: /归档分支/ })).toBeNull()

    const altCard = screen.getByTestId(`branch-item-${ALT_BRANCH_ID}`)
    fireEvent.click(within(altCard).getByRole('button', { name: '重命名分支 潜入暗巷线' }))

    const editInput = within(altCard).getByLabelText('编辑分支名称')
    fireEvent.change(editInput, { target: { value: '暗巷潜行终章' } })
    fireEvent.click(within(altCard).getByRole('button', { name: '保存分支名称' }))

    await waitFor(() => {
      expect(mockUpdateSessionBranch).toHaveBeenCalledWith(SESSION_ID, ALT_BRANCH_ID, {
        name: '暗巷潜行终章',
      })
    })

    fireEvent.click(within(altCard).getByRole('button', { name: '归档分支 潜入暗巷线' }))
    expect(await screen.findByText('确认归档剧情分支')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '确认归档' }))

    await waitFor(() => {
      expect(mockUpdateSessionBranch).toHaveBeenCalledWith(SESSION_ID, ALT_BRANCH_ID, {
        status: 'archived',
      })
    })
  })
})
