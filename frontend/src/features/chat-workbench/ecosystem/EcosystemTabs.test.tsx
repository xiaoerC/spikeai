import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ModMatrixTab } from '@/features/chat-workbench/ecosystem/ModMatrixTab'
import { TavernPresetTab } from '@/features/chat-workbench/ecosystem/TavernPresetTab'
import { WorldBookInspectorTab } from '@/features/chat-workbench/ecosystem/WorldBookInspectorTab'
import { useAuthStore } from '@/stores/authStore'
import { useChatRuntimeStore } from '@/stores/chatRuntimeStore'
import type { ApiSchema } from '@/types/api'

const mockFetchWorldBooks = vi.fn()
const mockFetchWorldBookDetail = vi.fn()
const mockCreateWorldBook = vi.fn()
const mockCreateWorldBookEntry = vi.fn()
const mockUpdateWorldBookEntry = vi.fn()
const mockDeleteWorldBookEntry = vi.fn()
const mockTestWorldBookRecall = vi.fn()
const mockFetchMods = vi.fn()
const mockFetchActiveModMatrix = vi.fn()
const mockPurchaseMod = vi.fn()
const mockActivateMod = vi.fn()
const mockReorderActiveMods = vi.fn()
const mockFetchTavernPresets = vi.fn()
const mockCreateTavernPreset = vi.fn()
const mockUpdateTavernPreset = vi.fn()
const mockDeleteTavernPreset = vi.fn()
const mockTestTavernRegex = vi.fn()
const mockToastSuccess = vi.fn()
const mockToastError = vi.fn()

vi.mock('@/services/ecosystemApi', () => ({
  fetchWorldBooks: (...args: unknown[]) => mockFetchWorldBooks(...args),
  fetchWorldBookDetail: (...args: unknown[]) => mockFetchWorldBookDetail(...args),
  createWorldBook: (...args: unknown[]) => mockCreateWorldBook(...args),
  createWorldBookEntry: (...args: unknown[]) => mockCreateWorldBookEntry(...args),
  updateWorldBookEntry: (...args: unknown[]) => mockUpdateWorldBookEntry(...args),
  deleteWorldBookEntry: (...args: unknown[]) => mockDeleteWorldBookEntry(...args),
  testWorldBookRecall: (...args: unknown[]) => mockTestWorldBookRecall(...args),
  fetchMods: (...args: unknown[]) => mockFetchMods(...args),
  fetchActiveModMatrix: (...args: unknown[]) => mockFetchActiveModMatrix(...args),
  purchaseMod: (...args: unknown[]) => mockPurchaseMod(...args),
  activateMod: (...args: unknown[]) => mockActivateMod(...args),
  reorderActiveMods: (...args: unknown[]) => mockReorderActiveMods(...args),
  fetchTavernPresets: (...args: unknown[]) => mockFetchTavernPresets(...args),
  createTavernPreset: (...args: unknown[]) => mockCreateTavernPreset(...args),
  updateTavernPreset: (...args: unknown[]) => mockUpdateTavernPreset(...args),
  deleteTavernPreset: (...args: unknown[]) => mockDeleteTavernPreset(...args),
  testTavernRegex: (...args: unknown[]) => mockTestTavernRegex(...args),
}))

vi.mock('sonner', () => ({
  toast: {
    success: (...args: unknown[]) => mockToastSuccess(...args),
    error: (...args: unknown[]) => mockToastError(...args),
  },
}))

const OWNER_ID = '11111111-1111-4111-8111-111111111111'

const WB_MINE: ApiSchema<'WorldBookSummaryData'>[] = [
  {
    id: 'wb-1',
    owner_user_id: OWNER_ID,
    name: '雾都编年史',
    description: '蒸汽朋克港城势力与禁忌条约',
    is_public: false,
    entry_count: 2,
    token_budget: 2048,
    version: 3,
    created_at: '2026-01-10T00:00:00Z',
    updated_at: '2026-01-12T00:00:00Z',
  },
  {
    id: 'wb-2',
    owner_user_id: OWNER_ID,
    name: '深空星图志',
    description: '跃迁航路与殖民星域档案',
    is_public: true,
    entry_count: 1,
    token_budget: 1024,
    version: 1,
    created_at: '2026-01-11T00:00:00Z',
    updated_at: '2026-01-12T00:00:00Z',
  },
]

const WB_DETAIL_1: ApiSchema<'WorldBookDetailData'> = {
  ...WB_MINE[0]!,
  entries: [
    {
      id: 'entry-1',
      world_book_id: 'wb-1',
      title: '黑曜石港夜禁令',
      keys: ['黑曜石港', '夜禁'],
      secondary_keys: ['缉私队'],
      selective: true,
      selective_logic: 'and_any',
      constant: false,
      enabled: true,
      position: 'before_char',
      depth: 4,
      insertion_order: 100,
      has_embedding: true,
      token_count: 42,
      content: '每逢雾潮降临，黑曜石港内环在午夜后全面戒严。',
      created_at: '2026-01-10T00:00:00Z',
      updated_at: '2026-01-12T00:00:00Z',
    },
  ],
}

const ACTIVE_MOD_MATRIX: ApiSchema<'ActiveModMatrixData'> = {
  items: [
    {
      id: 'act-1',
      mod_id: 'mod-1',
      mod_name: '暗夜文风增强',
      mod_summary: '强化环境氛围与细节描写',
      mod_category: 'writing',
      mod_status: 'published',
      mod_version: '1.2.0',
      price_currency: 'star',
      price_amount: 0,
      priority_order: 10,
      is_active: true,
      updated_at: '2026-02-01T00:00:00Z',
    },
    {
      id: 'act-2',
      mod_id: 'mod-2',
      mod_name: '战斗数值状态机',
      mod_summary: '自动追踪生命值与理智波动',
      mod_category: 'state_engine',
      mod_status: 'published',
      mod_version: '2.0.1',
      price_currency: 'moon',
      price_amount: 30,
      priority_order: 20,
      is_active: true,
      updated_at: '2026-02-01T00:00:00Z',
    },
  ],
  patch_summary: {
    active_mod_ids: ['mod-1', 'mod-2'],
    patches_by_anchor: {
      after_char: ['补丁 A', '补丁 B'],
      output_style: ['文风补丁 C'],
    },
    regex_rules: [{ name: 'strip-debug' }],
    default_variables: { hp: 100, sanity: 80 },
  },
}

const MARKET_MODS: ApiSchema<'PaginatedData_ModItemData_'> = {
  items: [
    {
      id: 'mod-paid',
      creator_id: '22222222-2222-4222-8222-222222222222',
      name: '克苏鲁理智检定',
      summary: '引入 SAN 值与疯狂检定机制',
      category: 'state_engine',
      price_currency: 'star',
      price_amount: 120,
      prompt_patch_count: 3,
      version: '1.0.0',
      status: 'published',
      install_count: 88,
      is_purchased: false,
      is_active: false,
      created_at: '2026-02-01T00:00:00Z',
      updated_at: '2026-02-01T00:00:00Z',
    },
    {
      id: 'mod-free',
      creator_id: OWNER_ID,
      name: '慢热节奏引导',
      summary: '控制剧情推进速率',
      category: 'gameplay',
      price_currency: 'star',
      price_amount: 0,
      prompt_patch_count: 1,
      version: '1.1.0',
      status: 'published',
      install_count: 240,
      is_purchased: true,
      is_active: false,
      created_at: '2026-02-01T00:00:00Z',
      updated_at: '2026-02-01T00:00:00Z',
    },
  ],
  total: 2,
  page: 1,
  page_size: 30,
  has_more: false,
}

const PRESET_LIST: ApiSchema<'TavernPresetListData'> = {
  items: [
    {
      id: 'preset-sys',
      scope: 'system',
      owner_user_id: null,
      name: '官方电影叙事',
      description: '均衡描写与对话张力',
      is_default: true,
      is_active: true,
      sampling_params_json: { temperature: 0.8, top_p: 0.92, max_tokens: 2048 },
      prompts_json: [{ identifier: 'main', name: '主提示词', role: 'system', content: '保持电影镜头感' }],
      version: 1,
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    },
    {
      id: 'preset-user',
      scope: 'user',
      owner_user_id: OWNER_ID,
      name: '深夜悬疑独白',
      description: '偏冷峻克制的心理描写',
      is_default: false,
      is_active: true,
      sampling_params_json: { temperature: 0.95, top_p: 0.9, max_tokens: 3072 },
      prompts_json: [{ identifier: 'main', name: '主提示词', role: 'system', content: '使用第一人称内心独白' }],
      version: 2,
      created_at: '2026-01-05T00:00:00Z',
      updated_at: '2026-01-06T00:00:00Z',
    },
  ],
  total: 2,
}

function renderWithQuery(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })
  return render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>)
}

describe('EcosystemTabs', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    Object.defineProperty(window, 'matchMedia', {
      writable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        matches: true,
        media: query,
        onchange: null,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        addListener: vi.fn(),
        removeListener: vi.fn(),
        dispatchEvent: vi.fn(),
      })),
    })
    useChatRuntimeStore.setState({ hitWorldbookIds: [] })
    useAuthStore.setState({
      accessToken: 'test-token',
      user: {
        user_id: OWNER_ID,
        email: 'creator@naro.test',
        username: '叙梦测试员',
        is_custom_username: true,
        avatar_url: '',
        bio: '',
        invite_code: 'TEST01',
        vip_level: 0,
        player_level: 1,
        player_xp: 0,
        creator_level: 1,
        creator_xp: 0,
        badges: [],
        star_coins: 500,
        moon_gems: 20,
        created_at: '2026-01-01T00:00:00Z',
      },
      hydrated: true,
    })
  })

  afterEach(() => {
    cleanup()
  })

  it('WorldBookInspectorTab 高亮本轮命中世界书、切换会话挂载并展示混合召回来源与语义降级提示', async () => {
    useChatRuntimeStore.setState({ hitWorldbookIds: ['wb-1'] })
    mockFetchWorldBooks.mockImplementation(async (params?: { scope?: string }) => ({
      items: params?.scope === 'public' ? [] : WB_MINE,
      total: params?.scope === 'public' ? 0 : WB_MINE.length,
      page: 1,
      page_size: 50,
      has_more: false,
    }))
    mockFetchWorldBookDetail.mockResolvedValue(WB_DETAIL_1)
    mockCreateWorldBookEntry.mockResolvedValue({
      ...WB_DETAIL_1.entries![0]!,
      id: 'entry-new',
      title: '钟楼密道',
    })
    mockDeleteWorldBookEntry.mockResolvedValue({ deleted_id: 'entry-1', world_book_version: 4 })
    mockTestWorldBookRecall.mockResolvedValue({
      degraded_semantic: true,
      degrade_reason: 'embedding_model_unavailable',
      truncated_count: 1,
      hit_entry_ids: ['e-c', 'e-k', 'e-s'],
      hit_worldbook_ids: ['wb-1'],
      hits: [
        {
          entry_id: 'e-c',
          world_book_id: 'wb-1',
          title: '世界观总纲',
          content: '常驻注入的雾都背景设定',
          source: 'constant',
          score: 1,
          token_count: 30,
        },
        {
          entry_id: 'e-k',
          world_book_id: 'wb-1',
          title: '黑曜石港夜禁令',
          content: '命中关键词黑曜石港的条款',
          source: 'keyword',
          score: 0.95,
          token_count: 42,
        },
        {
          entry_id: 'e-s',
          world_book_id: 'wb-1',
          title: '蒸汽巡逻艇',
          content: '语义关联召回的海防巡逻规则',
          source: 'semantic',
          score: 0.78,
          token_count: 35,
        },
      ],
    })

    const onUpdateMountedIds = vi.fn().mockResolvedValue(undefined)
    renderWithQuery(
      <WorldBookInspectorTab
        sessionId="sess-1"
        characterId="char-1"
        mountedWorldbookIds={['wb-1']}
        onUpdateMountedIds={onUpdateMountedIds}
      />,
    )

    await waitFor(() => {
      expect(screen.getByText('命中 1 本')).toBeTruthy()
      expect(screen.getByText('本轮命中')).toBeTruthy()
    })

    const mountBtn = screen.getByRole('button', { name: /挂载到会话/ })
    fireEvent.click(mountBtn)
    await waitFor(() => {
      expect(onUpdateMountedIds).toHaveBeenCalledWith(['wb-1', 'wb-2'])
    })

    const unmountBtn = screen.getByRole('button', { name: /卸载/ })
    fireEvent.click(unmountBtn)
    await waitFor(() => {
      expect(onUpdateMountedIds).toHaveBeenCalledWith([])
    })

    const manageButtons = screen.getAllByRole('button', { name: /管理词条与测试/ })
    fireEvent.click(manageButtons[0]!)

    await waitFor(() => {
      expect(mockFetchWorldBookDetail).toHaveBeenCalledWith('wb-1', expect.anything())
      expect(screen.getByText('黑曜石港夜禁令')).toBeTruthy()
    })

    fireEvent.click(screen.getByRole('button', { name: /新增词条/ }))
    fireEvent.change(screen.getByLabelText(/词条标题/), { target: { value: '钟楼密道' } })
    fireEvent.change(screen.getByLabelText(/主关键词/), { target: { value: '钟楼, 密道' } })
    fireEvent.change(screen.getByLabelText(/词条正文/), { target: { value: '钟楼底座藏有通往港口的地下暗河。' } })
    fireEvent.click(screen.getByRole('button', { name: '添加词条' }))

    await waitFor(() => {
      expect(mockCreateWorldBookEntry).toHaveBeenCalledWith(
        'wb-1',
        expect.objectContaining({
          title: '钟楼密道',
          keys: ['钟楼', '密道'],
          content: '钟楼底座藏有通往港口的地下暗河。',
        }),
      )
    })

    fireEvent.change(screen.getByLabelText('召回测试文本'), { target: { value: '午夜潜入黑曜石港' } })
    fireEvent.click(screen.getByRole('button', { name: '测试召回' }))

    await waitFor(() => {
      expect(mockTestWorldBookRecall).toHaveBeenCalledWith('wb-1', {
        query_text: '午夜潜入黑曜石港',
        character_id: 'char-1',
      })
      expect(screen.getByText('常驻')).toBeTruthy()
      expect(screen.getByText('关键词')).toBeTruthy()
      expect(screen.getByText('语义')).toBeTruthy()
      expect(screen.getByText(/语义通道已平滑降级/)).toBeTruthy()
    })

    fireEvent.click(screen.getByRole('button', { name: '删除词条 黑曜石港夜禁令' }))
    const confirmDeleteBtn = await screen.findByRole('button', { name: '确认删除' })
    fireEvent.click(confirmDeleteBtn)
    await waitFor(() => {
      expect(mockDeleteWorldBookEntry).toHaveBeenCalledWith('wb-1', 'entry-1')
    })
  })

  it('ModMatrixTab 支持激活矩阵上下重排保存以及广场未购付费 Mod 二次确认购买', async () => {
    mockFetchActiveModMatrix.mockResolvedValue(ACTIVE_MOD_MATRIX)
    mockReorderActiveMods.mockResolvedValue({
      ...ACTIVE_MOD_MATRIX,
      items: [
        { ...ACTIVE_MOD_MATRIX.items![1]!, priority_order: 10 },
        { ...ACTIVE_MOD_MATRIX.items![0]!, priority_order: 20 },
      ],
    })
    mockFetchMods.mockResolvedValue(MARKET_MODS)
    mockPurchaseMod.mockResolvedValue({
      mod_id: 'mod-paid',
      currency: 'star',
      amount_paid: 120,
      creator_net_amount: 108,
      platform_fee: 12,
      buyer_balance_after: 380,
      already_owned: false,
    })
    mockActivateMod.mockResolvedValue(ACTIVE_MOD_MATRIX.items![0]!)

    renderWithQuery(<ModMatrixTab sessionId="sess-1" />)

    await waitFor(() => {
      expect(screen.getByText('暗夜文风增强')).toBeTruthy()
      expect(screen.getByText('角色后 · 2 条')).toBeTruthy()
      expect(screen.getByText('输出文风 · 1 条')).toBeTruthy()
    })

    const saveBtn = screen.getByRole('button', { name: /保存优先级/ }) as HTMLButtonElement
    expect(saveBtn.disabled).toBe(true)

    fireEvent.click(screen.getByRole('button', { name: '下移 暗夜文风增强' }))
    expect(saveBtn.disabled).toBe(false)

    fireEvent.click(saveBtn)
    await waitFor(() => {
      expect(mockReorderActiveMods).toHaveBeenCalledWith({
        items: [
          { mod_id: 'mod-2', priority_order: 10, is_active: true },
          { mod_id: 'mod-1', priority_order: 20, is_active: true },
        ],
      })
    })

    fireEvent.click(screen.getByRole('tab', { name: /Mod 广场/ }))

    await waitFor(() => {
      expect(screen.getByText('克苏鲁理智检定')).toBeTruthy()
      expect(screen.getByText('120 星元')).toBeTruthy()
    })

    const catGroup = screen.getByRole('group', { name: '按分类筛选 Mod' })
    fireEvent.click(within(catGroup).getByRole('button', { name: '状态机' }))
    await waitFor(() => {
      expect(mockFetchMods).toHaveBeenCalledWith(
        expect.objectContaining({ category: 'state_engine' }),
        expect.anything(),
      )
    })

    const buyButton = await screen.findByRole('button', { name: '购买解锁' })
    fireEvent.click(buyButton)
    const confirmBuyBtn = await screen.findByRole('button', { name: '确认购买' })
    fireEvent.click(confirmBuyBtn)

    await waitFor(() => {
      expect(mockPurchaseMod).toHaveBeenCalledWith('mod-paid', expect.stringMatching(/^mod-buy-/))
      expect(mockToastSuccess).toHaveBeenCalledWith(expect.stringContaining('已解锁「克苏鲁理智检定」'))
    })

    fireEvent.click(screen.getByRole('button', { name: '启用' }))
    await waitFor(() => {
      expect(mockActivateMod).toHaveBeenCalledWith('mod-free', { is_active: true, priority_order: null })
    })
  })

  it('TavernPresetTab 区分系统与个人预设、切换预设并展示安全正则沙箱匹配与超时熔断提示', async () => {
    mockFetchTavernPresets.mockResolvedValue(PRESET_LIST)
    mockCreateTavernPreset.mockResolvedValue({
      ...PRESET_LIST.items![1]!,
      id: 'preset-new',
      name: '高张力群像',
    })
    mockDeleteTavernPreset.mockResolvedValue({ deleted: true, deleted_id: 'preset-user' })
    mockTestTavernRegex
      .mockResolvedValueOnce({
        matched: true,
        match_count: 2,
        matches: ['<think>a</think>', '<think>b</think>'],
        output_text: '保留的叙事正文',
        timed_out: false,
        error: null,
        elapsed_ms: 1.42,
      })
      .mockResolvedValueOnce({
        matched: false,
        match_count: 0,
        matches: [],
        output_text: 'aaaaaaaaaaaaaaaaaaaaaaaa!',
        timed_out: true,
        error: null,
        elapsed_ms: 200.5,
      })

    const onSelectPreset = vi.fn().mockResolvedValue(undefined)
    renderWithQuery(<TavernPresetTab sessionId="sess-1" activePresetId="preset-sys" onSelectPreset={onSelectPreset} />)

    await waitFor(() => {
      expect(screen.getByText('官方电影叙事')).toBeTruthy()
      expect(screen.getByText('深夜悬疑独白')).toBeTruthy()
      expect(screen.getByText('只读')).toBeTruthy()
    })

    expect(screen.queryByRole('button', { name: '编辑预设 官方电影叙事' })).toBeNull()
    expect(screen.getByRole('button', { name: '编辑预设 深夜悬疑独白' })).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: '设为当前预设' }))
    await waitFor(() => {
      expect(onSelectPreset).toHaveBeenCalledWith('preset-user')
    })

    fireEvent.click(screen.getByRole('button', { name: /新建预设/ }))
    fireEvent.change(await screen.findByLabelText(/预设名称/), { target: { value: '高张力群像' } })
    fireEvent.change(screen.getByLabelText(/Temperature/), { target: { value: '1.1' } })
    fireEvent.change(screen.getByLabelText(/主提示词槽位概要/), { target: { value: '强化多角色立场冲突' } })
    fireEvent.click(screen.getByRole('button', { name: '创建预设' }))

    await waitFor(() => {
      expect(mockCreateTavernPreset).toHaveBeenCalledWith(
        expect.objectContaining({
          name: '高张力群像',
          sampling_params_json: expect.objectContaining({ temperature: 1.1 }),
        }),
      )
    })

    fireEvent.click(screen.getByRole('button', { name: '删除预设 深夜悬疑独白' }))
    fireEvent.click(await screen.findByRole('button', { name: '确认删除' }))
    await waitFor(() => {
      expect(mockDeleteTavernPreset).toHaveBeenCalledWith('preset-user')
    })

    fireEvent.click(screen.getByRole('button', { name: /展开测试/ }))
    fireEvent.change(screen.getByLabelText(/正则表达式/), { target: { value: '<think>[\\s\\S]*?</think>' } })
    fireEvent.change(screen.getByLabelText(/测试样本文本/), {
      target: { value: '<think>a</think>保留的叙事正文<think>b</think>' },
    })
    fireEvent.click(screen.getByRole('button', { name: '运行正则测试' }))

    await waitFor(() => {
      expect(mockTestTavernRegex).toHaveBeenCalledTimes(1)
      expect(screen.getByText('命中 2 次')).toBeTruthy()
      expect(screen.getByText('耗时 1.42 ms')).toBeTruthy()
      expect(screen.getByText('保留的叙事正文')).toBeTruthy()
    })

    fireEvent.change(screen.getByLabelText(/正则表达式/), { target: { value: '(a+)+$' } })
    fireEvent.change(screen.getByLabelText(/测试样本文本/), { target: { value: 'aaaaaaaaaaaaaaaaaaaaaaaa!' } })
    fireEvent.click(screen.getByRole('button', { name: '运行正则测试' }))

    await waitFor(() => {
      expect(mockTestTavernRegex).toHaveBeenCalledTimes(2)
      expect(screen.getByText(/触发 0\.2s 防 ReDoS 超时熔断/)).toBeTruthy()
    })
  })
})
