import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// 补齐 happy-dom 中 Node.prototype.nodeName 与真实浏览器 DOM 规范差异，保障 DOMPurify 净化链路运行
vi.hoisted(() => {
  if (typeof window === 'undefined' || !window.Node?.prototype) return
  const proto = window.Node.prototype
  const origDesc = Object.getOwnPropertyDescriptor(proto, 'nodeName')
  Object.defineProperty(proto, 'nodeName', {
    configurable: true,
    get(this: Node) {
      if (this.nodeType === 1) return (this as Element).tagName || ''
      if (this.nodeType === 3) return '#text'
      if (this.nodeType === 8) return '#comment'
      if (this.nodeType === 9) return '#document'
      if (this.nodeType === 11) return '#document-fragment'
      return origDesc?.get?.call(this) ?? ''
    },
  })
})

import { toast } from 'sonner'
import { CharacterInfoTab } from '@/features/chat-workbench/inspector/CharacterInfoTab'
import { ControlPanelEditor } from '@/features/chat-workbench/inspector/ControlPanelEditor'
import {
  CONTROL_VARIABLES_META,
  DEFAULT_CONTROL_VARIABLES_MAP,
} from '@/features/chat-workbench/inspector/controlVariablesMeta'
import { ModelSelectorSheet } from '@/features/chat-workbench/inspector/ModelSelectorSheet'
import { NarrativeStatePanel } from '@/features/chat-workbench/inspector/NarrativeStatePanel'
import * as characterApi from '@/services/characterApi'
import * as chatWorkbenchApi from '@/services/chatWorkbenchApi'
import { ApiBusinessError } from '@/services/http'
import type { ApiSchema } from '@/types/api'

vi.mock('@/services/chatWorkbenchApi', () => ({
  fetchNarrativeState: vi.fn(),
  updateNarrativeState: vi.fn(),
  fetchControlPanel: vi.fn(),
  updateControlPanel: vi.fn(),
  fetchPublicLLMModels: vi.fn(),
}))

vi.mock('@/services/characterApi', () => ({
  fetchCharacterDetail: vi.fn(),
}))

vi.mock('sonner', () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    info: vi.fn(),
  },
}))

const SESSION_ID = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
const CHARACTER_ID = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'

const EXPECTED_38_KEYS = [
  'writing_style',
  'narrative_perspective',
  'tense_style',
  'language_register',
  'metaphor_density',
  'sensory_detail_level',
  'pacing_speed',
  'dialogue_density',
  'action_description_level',
  'inner_monologue_level',
  'min_output_chars',
  'max_output_chars',
  'emotional_tension',
  'conflict_intensity',
  'romance_subtlety',
  'humor_level',
  'suspense_level',
  'plot_twist_frequency',
  'character_ooc_guard',
  'respect_user_agency',
  'proactive_npc_initiative',
  'npc_memory_persistence',
  'allow_multi_npc_cast',
  'relationship_progression_rate',
  'world_logic_strictness',
  'reasoning_depth',
  'foreshadowing_enabled',
  'environmental_reactivity',
  'consequence_realism',
  'time_progression_mode',
  'state_sync_enabled',
  'state_sync_interval',
  'track_inventory_changes',
  'track_quest_progress',
  'anti_repetition_strength',
  'cliche_avoidance_level',
  'forbidden_phrases',
  'ending_hook_style',
] as const

function createNarrativeStateMock(): ApiSchema<'NarrativeStateData'> {
  return {
    session_id: SESSION_ID,
    branch_id: null,
    turn_count: 12,
    version: 3,
    updated_at: '2026-06-01T12:00:00Z',
    time_location: {
      era: '蒸汽纪元 1894',
      date_label: '霜月十四日',
      time_of_day: '深夜',
      location: '旧钟楼广场',
      sub_location: '守灯人阁楼',
      weather: '细雨浓雾',
      atmosphere: '煤气灯光晕在雾气里微弱晃动',
    },
    protagonist: {
      name: '林深',
      title: '见习调查员',
      mood: '警觉',
      health: 82,
      energy: 65,
      buffs: ['夜视祝福', '冷静专注'],
      attributes: { 灵感: 16, 交涉: 14 },
      status_summary: '手握琥珀提灯，正核对钟楼残页。',
    },
    relationships: [
      {
        npc_id: 'npc_celine',
        name: '赛琳',
        affinity: 48,
        stance: 'friendly',
        bond_label: '同行守灯人',
        notes: '已分享旧城区密道地图。',
      },
    ],
    inventory: [
      {
        item_id: 'item_lamp',
        name: '琥珀油灯',
        category: 'equipment',
        quantity: 1,
        equipped: true,
        description: '可照见记忆残影的古老提灯。',
      },
    ],
    quests: [
      {
        quest_id: 'quest_bell',
        title: '追查午夜钟声失准之谜',
        status: 'active',
        progress: '已取得 2/3 枚黄铜齿轮',
        summary: '在雾散之前找出篡改钟楼发条的幕后黑手。',
      },
      {
        quest_id: 'quest_note',
        title: '护送迷途信使',
        status: 'completed',
        progress: '已安全抵达邮局',
        summary: '完成夜间护送委托。',
      },
    ],
    events: [
      {
        event_id: 'ev_fog',
        title: '旧城区黑雾骤起',
        turn_number: 8,
        summary: '钟楼指针逆转三格，街灯集体转暗。',
        impact: '所有室外感知判定难度上升。',
      },
    ],
  }
}

function createControlPanelMock(): ApiSchema<'ControlPanelData'> {
  return {
    session_id: SESSION_ID,
    user_name: '林深',
    user_persona: '擅长档案破译的雾都调查员',
    custom_prompt: '保持克制悬疑的电影镜头语言',
    variables: { ...DEFAULT_CONTROL_VARIABLES_MAP },
    memory_blocks: [
      {
        id: 'mem_1',
        title: '密道暗号',
        content: '敲门三短一长即可进入地下档案馆。',
        enabled: true,
        priority: 10,
      },
    ],
    text_replacements: [
      {
        pattern: '雾城',
        replacement: '雾都',
        scope: 'output',
        is_regex: false,
        enabled: true,
      },
    ],
    bgm_enabled: true,
    tts_voice: '',
    version: 2,
    updated_at: '2026-06-01T12:00:00Z',
  }
}

function createModelsMock(): ApiSchema<'PublicLLMModelListData'> {
  return {
    total: 2,
    items: [
      {
        id: 'model-free-1',
        model_key: 'naro-lite',
        display_name: '叙梦轻享 Lite',
        tier: 'free',
        currency: 'star',
        cost_per_turn: 0,
        input_price_per_1k: 0,
        output_price_per_1k: 0,
        context_window: 32000,
        max_output_tokens: 4096,
        supports_reasoning: false,
        ttft_ms: 380,
        success_rate: 0.996,
        truncation_rate: 0.008,
        load_level: 'low',
        sample_count: 120,
        sort_order: 10,
      },
      {
        id: 'model-reason-1',
        model_key: 'naro-deep-r1',
        display_name: '叙梦深思 R1',
        tier: 'reasoning',
        currency: 'moon',
        cost_per_turn: 18,
        input_price_per_1k: 2,
        output_price_per_1k: 6,
        context_window: 128000,
        max_output_tokens: 8192,
        supports_reasoning: true,
        ttft_ms: 1450,
        success_rate: 0.985,
        truncation_rate: 0.021,
        load_level: 'medium',
        sample_count: 85,
        sort_order: 20,
      },
    ],
  }
}

function createCharacterDetailMock(): ApiSchema<'CharacterDetailData'> {
  return {
    id: CHARACTER_ID,
    creator_id: 'cccccccc-cccc-4ccc-8ccc-cccccccccccc',
    name: '赛琳·雾都守灯人',
    tagline: '在永夜煤气灯下收拢遗失的记忆。',
    category: '奇幻悬疑',
    status: 'published',
    spec_version: 'v3',
    character_version: '1.1.0',
    avatar_url: '',
    banner_url: '',
    prologue_html: '<p onclick="window.__xss = 1">雾气正沿着钟楼石阶漫上来。</p><script>window.__evil = 1</script>',
    description: '守候雾都旧城区三十年的最后一位提灯人。',
    personality: '温柔沉静，观察入微。',
    scenario: '蒸汽与神秘学交织的雨夜孤城。',
    creator_notes: '适合悬疑推理与慢热互动。',
    tags: ['奇幻', '悬疑'],
    world_book_entry_count: 9,
    created_at: '2026-06-01T00:00:00Z',
    updated_at: '2026-06-01T00:00:00Z',
    creator: {
      user_id: 'cccccccc-cccc-4ccc-8ccc-cccccccccccc',
      username: '墨迹工坊',
      creator_level: 3,
      follower_count: 150,
    },
    metrics: {
      average_rating: 4.8,
      chat_count: 120,
      comment_count: 12,
      favorite_count: 64,
      hot_score: 98,
      like_count: 88,
      rating_count: 40,
    },
  }
}

function renderWithProviders(ui: ReactElement, initialRoute = '/chat/test') {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialRoute]}>
        <Routes>
          <Route path="/chat/test" element={ui} />
          <Route path="/characters/:characterId" element={<div>完整角色详情页</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  vi.clearAllMocks()
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    configurable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: query.includes('768px'),
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  })
})

afterEach(() => {
  cleanup()
})

describe('controlVariablesMeta', () => {
  it('完整对齐后端全部 38 项主控变量键名且无重复遗漏', () => {
    expect(CONTROL_VARIABLES_META).toHaveLength(38)
    const metaKeys = CONTROL_VARIABLES_META.map((item) => item.key)
    expect(new Set(metaKeys).size).toBe(38)
    for (const key of EXPECTED_38_KEYS) {
      expect(metaKeys).toContain(key)
      expect(key in DEFAULT_CONTROL_VARIABLES_MAP).toBe(true)
    }
  })
})

describe('NarrativeStatePanel', () => {
  it('支持 6-Tab 切换展示时空、主角、关系、背包、任务、事件并就地保存时空微调', async () => {
    const initialState = createNarrativeStateMock()
    vi.mocked(chatWorkbenchApi.fetchNarrativeState).mockResolvedValue(initialState)
    vi.mocked(chatWorkbenchApi.updateNarrativeState).mockResolvedValue({
      ...initialState,
      version: 4,
      time_location: {
        ...initialState.time_location,
        weather: '雷阵雨',
      },
    })

    renderWithProviders(<NarrativeStatePanel sessionId={SESSION_ID} />)

    expect(await screen.findByText('第 12 回合')).toBeTruthy()
    expect(screen.getByText('蒸汽纪元 1894')).toBeTruthy()
    expect(screen.getByText('旧钟楼广场')).toBeTruthy()

    // 时空就地微调并调用 updateNarrativeState
    fireEvent.click(screen.getByRole('button', { name: /微调时空/ }))
    fireEvent.change(screen.getByLabelText('天气'), { target: { value: '雷阵雨' } })
    fireEvent.click(screen.getByRole('button', { name: /保存时空/ }))

    await waitFor(() => {
      expect(chatWorkbenchApi.updateNarrativeState).toHaveBeenCalledWith(
        SESSION_ID,
        expect.objectContaining({
          expected_version: 3,
          time_location: expect.objectContaining({ weather: '雷阵雨' }),
        }),
      )
    })
    expect(await screen.findByText('雷阵雨')).toBeTruthy()

    // Tab 2: 主角
    fireEvent.click(screen.getByRole('tab', { name: /主角/ }))
    expect(screen.getByText('林深')).toBeTruthy()
    expect(screen.getByText('82 / 100')).toBeTruthy()
    expect(screen.getByText('65 / 100')).toBeTruthy()
    expect(screen.getByText('夜视祝福')).toBeTruthy()
    expect(screen.getByText('灵感')).toBeTruthy()

    // Tab 3: 关系
    fireEvent.click(screen.getByRole('tab', { name: /关系/ }))
    expect(screen.getByText('赛琳')).toBeTruthy()
    expect(screen.getByText('好感 +48')).toBeTruthy()
    expect(screen.getByText('同行守灯人')).toBeTruthy()

    // Tab 4: 背包
    fireEvent.click(screen.getByRole('tab', { name: /背包/ }))
    expect(screen.getByText('琥珀油灯')).toBeTruthy()
    expect(screen.getByText('已装备')).toBeTruthy()
    expect(screen.getByText('×1')).toBeTruthy()

    // Tab 5: 任务
    fireEvent.click(screen.getByRole('tab', { name: /任务/ }))
    expect(screen.getByText('追查午夜钟声失准之谜')).toBeTruthy()
    expect(screen.getByText('进行中')).toBeTruthy()
    expect(screen.getByText('已完成')).toBeTruthy()

    // Tab 6: 事件
    fireEvent.click(screen.getByRole('tab', { name: /事件/ }))
    expect(screen.getByText('旧城区黑雾骤起')).toBeTruthy()
    expect(screen.getByText('第 8 回合')).toBeTruthy()
  })
})

describe('ControlPanelEditor', () => {
  it('覆盖全部 38 项变量筛选检索、记忆块编辑并提交 updateControlPanel', async () => {
    const initialPanel = createControlPanelMock()
    vi.mocked(chatWorkbenchApi.fetchControlPanel).mockResolvedValue(initialPanel)
    vi.mocked(chatWorkbenchApi.updateControlPanel).mockResolvedValue({
      ...initialPanel,
      version: 3,
      user_name: '阿深',
    })

    renderWithProviders(<ControlPanelEditor sessionId={SESSION_ID} />)

    const nameInput = await screen.findByLabelText(/玩家称呼/)
    fireEvent.change(nameInput, { target: { value: '阿深' } })

    // 切换至 38 项变量，验证全量覆盖、搜索与不同控件类型编辑
    fireEvent.click(screen.getByRole('tab', { name: '38 项变量' }))
    expect(screen.getByRole('button', { name: '全部 (38)' })).toBeTruthy()

    fireEvent.change(screen.getByLabelText('搜索主控变量'), { target: { value: 'character_ooc_guard' } })
    const oocSwitch = screen.getByRole('switch', { name: '角色防 OOC 守护' })
    fireEvent.click(oocSwitch)

    fireEvent.change(screen.getByLabelText('搜索主控变量'), { target: { value: 'min_output_chars' } })
    fireEvent.change(screen.getByLabelText('单轮最短字数'), { target: { value: '360' } })

    fireEvent.change(screen.getByLabelText('搜索主控变量'), { target: { value: 'forbidden_phrases' } })
    fireEvent.change(screen.getByLabelText('禁用词与禁句清单'), { target: { value: '不禁、嘴角勾起' } })

    // 切换至记忆与词表，新增记忆块
    fireEvent.click(screen.getByRole('tab', { name: '记忆与词表' }))
    fireEvent.click(screen.getByRole('button', { name: /新增记忆块/ }))
    const memoryContentFields = screen.getAllByLabelText('记忆块正文')
    fireEvent.change(memoryContentFields[memoryContentFields.length - 1], {
      target: { value: '钟楼地窖钥匙藏在油画后面。' },
    })

    fireEvent.click(screen.getByRole('button', { name: /保存主控配置/ }))

    await waitFor(() => {
      expect(chatWorkbenchApi.updateControlPanel).toHaveBeenCalledWith(
        SESSION_ID,
        expect.objectContaining({
          user_name: '阿深',
          expected_version: 2,
          variables: expect.objectContaining({
            character_ooc_guard: false,
            min_output_chars: 360,
            forbidden_phrases: '不禁、嘴角勾起',
          }),
          memory_blocks: expect.arrayContaining([expect.objectContaining({ content: '钟楼地窖钥匙藏在油画后面。' })]),
        }),
      )
    })
    expect(toast.success).toHaveBeenCalledWith('主控配置已保存')
  })

  it('在保存返回 409 乐观锁冲突时展示刷新引导并弹出错误提示', async () => {
    vi.mocked(chatWorkbenchApi.fetchControlPanel).mockResolvedValue(createControlPanelMock())
    vi.mocked(chatWorkbenchApi.updateControlPanel).mockRejectedValue(
      new ApiBusinessError(409, '主控台配置已被其他请求更新', null, 409),
    )

    renderWithProviders(<ControlPanelEditor sessionId={SESSION_ID} />)

    await screen.findByLabelText(/玩家称呼/)
    fireEvent.click(screen.getByRole('button', { name: /保存主控配置/ }))

    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.getByRole('button', { name: /刷新最新配置/ })).toBeTruthy()
    expect(toast.error).toHaveBeenCalled()
  })
})

describe('CharacterInfoTab', () => {
  it('展示角色档案、安全净化序言并支持跳转完整角色页', async () => {
    vi.mocked(characterApi.fetchCharacterDetail).mockResolvedValue(createCharacterDetailMock())

    renderWithProviders(<CharacterInfoTab characterId={CHARACTER_ID} />)

    expect(await screen.findByText('赛琳·雾都守灯人')).toBeTruthy()
    expect(screen.getByText('守候雾都旧城区三十年的最后一位提灯人。')).toBeTruthy()
    expect(screen.getByText('蒸汽与神秘学交织的雨夜孤城。')).toBeTruthy()
    expect(screen.getByText('适合悬疑推理与慢热互动。')).toBeTruthy()
    expect(screen.getByText('雾气正沿着钟楼石阶漫上来。')).toBeTruthy()
    expect(document.querySelector('script')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: /查看完整角色页/ }))
    expect(await screen.findByText('完整角色详情页')).toBeTruthy()
  })
})

describe('ModelSelectorSheet', () => {
  it('展示模型实时透明指标（TTFT/成功率/截断率/费用/负载）并触发选用回调', async () => {
    vi.mocked(chatWorkbenchApi.fetchPublicLLMModels).mockResolvedValue(createModelsMock())
    const onSelectModel = vi.fn()
    const onOpenChange = vi.fn()

    renderWithProviders(
      <ModelSelectorSheet
        open={true}
        onOpenChange={onOpenChange}
        selectedModelId="model-free-1"
        onSelectModel={onSelectModel}
      />,
    )

    expect(await screen.findByText('叙梦轻享 Lite')).toBeTruthy()
    expect(screen.getByText('叙梦深思 R1')).toBeTruthy()
    expect(screen.getByText('380ms')).toBeTruthy()
    expect(screen.getByText('99.6%')).toBeTruthy()
    expect(screen.getByText('0.8%')).toBeTruthy()
    expect(screen.getByText('1.45s')).toBeTruthy()
    expect(screen.getByText('98.5%')).toBeTruthy()
    expect(screen.getByText('2.1%')).toBeTruthy()
    expect(screen.getByText('预冻结：最高 18 月华/轮')).toBeTruthy()
    expect(screen.getByText('空闲')).toBeTruthy()
    expect(screen.getByText('平稳')).toBeTruthy()

    // 按档位筛选推理模型并选中
    fireEvent.click(screen.getByRole('button', { name: /推理/ }))
    expect(screen.queryByText('叙梦轻享 Lite')).toBeNull()
    expect(screen.getByText('叙梦深思 R1')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: '选用' }))
    expect(onSelectModel).toHaveBeenCalledWith(expect.objectContaining({ id: 'model-reason-1' }))
    expect(onOpenChange).toHaveBeenCalledWith(false)
  })
})
