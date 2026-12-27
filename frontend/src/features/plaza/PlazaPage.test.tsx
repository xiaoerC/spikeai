import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { toast } from 'sonner'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { PlazaPage } from '@/features/plaza/PlazaPage'
import { fetchPublicSystemPresets } from '@/services/communityApi'
import {
  createTavernPreset,
  createWorldBook,
  createWorldBookEntry,
  fetchWorldBookDetail,
  fetchWorldBooks,
} from '@/services/ecosystemApi'
import { queryKeys } from '@/services/queryKeys'
import { useAuthStore } from '@/stores/authStore'
import type { ApiSchema } from '@/types/api'

vi.mock('sonner', () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}))

vi.mock('@/services/communityApi', () => ({
  fetchPublicSystemPresets: vi.fn(),
}))

vi.mock('@/services/ecosystemApi', () => ({
  fetchWorldBooks: vi.fn(),
  fetchWorldBookDetail: vi.fn(),
  createWorldBook: vi.fn(),
  createWorldBookEntry: vi.fn(),
  createTavernPreset: vi.fn(),
}))

const mockedFetchPublicPresets = vi.mocked(fetchPublicSystemPresets)
const mockedFetchWorldBooks = vi.mocked(fetchWorldBooks)
const mockedFetchWorldBookDetail = vi.mocked(fetchWorldBookDetail)
const mockedCreateWorldBook = vi.mocked(createWorldBook)
const mockedCreateWorldBookEntry = vi.mocked(createWorldBookEntry)
const mockedCreateTavernPreset = vi.mocked(createTavernPreset)

function buildMockUser(): ApiSchema<'UserProfileData'> {
  return {
    user_id: '99999999-9999-4999-8999-999999999999',
    username: '叙梦旅人',
    email: 'traveler@naro.test',
    avatar_url: '',
    bio: '',
    badges: [],
    invite_code: 'NARO01',
    is_custom_username: true,
    star_coins: 880,
    moon_gems: 120,
    player_level: 3,
    player_xp: 240,
    creator_level: 2,
    creator_xp: 120,
    vip_level: 0,
    created_at: '2026-01-01T00:00:00Z',
  }
}

function buildWorldBookSummary(
  overrides: Partial<ApiSchema<'WorldBookSummaryData'>> = {},
): ApiSchema<'WorldBookSummaryData'> {
  return {
    id: 'wb-1111-1111-1111-111111111111',
    owner_user_id: 'creator-1111',
    character_id: null,
    name: '雾都赛博编年史',
    description: '收录蒸汽义体、霓虹教会与暗巷交易规则的完整公开设定集。',
    is_public: true,
    entry_count: 2,
    scan_depth: 8,
    token_budget: 3072,
    recursive_scan: true,
    max_recursion_depth: 2,
    version: 5,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-02T00:00:00Z',
    ...overrides,
  }
}

function buildWorldBookDetail(): ApiSchema<'WorldBookDetailData'> {
  return {
    ...buildWorldBookSummary(),
    entries: [
      {
        id: 'entry-1',
        world_book_id: 'wb-1111-1111-1111-111111111111',
        title: '霓虹教会律条',
        keys: ['霓虹教会', '圣光芯片'],
        secondary_keys: [],
        selective: false,
        selective_logic: 'and_any',
        content: '凡植入圣光芯片者，子夜必须向钟楼回传记忆校验码。',
        constant: true,
        enabled: true,
        position: 'before_char',
        depth: 4,
        insertion_order: 10,
        token_count: 128,
        has_embedding: true,
        content_digest: 'sha-1',
        created_at: '2026-01-01T00:00:00Z',
        updated_at: '2026-01-01T00:00:00Z',
      },
      {
        id: 'entry-2',
        world_book_id: 'wb-1111-1111-1111-111111111111',
        title: '雾港黑市法则',
        keys: ['雾港', '义体交易'],
        secondary_keys: [],
        selective: false,
        selective_logic: 'and_any',
        content: '雾港只认星元与古董磁带，违约者会被回收神经接口。',
        constant: false,
        enabled: true,
        position: 'after_char',
        depth: 4,
        insertion_order: 20,
        token_count: 96,
        has_embedding: false,
        content_digest: 'sha-2',
        created_at: '2026-01-01T00:00:00Z',
        updated_at: '2026-01-01T00:00:00Z',
      },
    ],
  }
}

function buildSystemPreset(overrides: Partial<ApiSchema<'TavernPresetData'>> = {}): ApiSchema<'TavernPresetData'> {
  return {
    id: 'preset-sys-01',
    owner_user_id: null,
    scope: 'system',
    name: '电影级慢热叙事预设',
    description: '强调环境光影描写与角色心理暗流，适合中长篇沉浸剧情。',
    is_default: true,
    is_active: true,
    sampling_params_json: {
      temperature: 0.92,
      top_p: 0.9,
      max_tokens: 4096,
    },
    prompts_json: [
      {
        identifier: 'main',
        name: '核心叙事主指令',
        role: 'system',
        content: '请以细腻镜头感推进 {{char}} 与 {{user}} 的对手戏，避免流水账。',
        marker: false,
        enabled: true,
      },
      {
        identifier: 'style',
        name: '节奏约束',
        role: 'assistant',
        content: '每段结尾保留自然可接续的动作或对白钩子。',
        marker: false,
        enabled: true,
      },
    ],
    prompt_order_json: [
      { identifier: 'main', enabled: true },
      { identifier: 'style', enabled: true },
    ],
    regex_scripts_json: [
      {
        id: 'rx-1',
        name: '清理多余空行',
        pattern: '\\n{3,}',
        flags: 'm',
        enabled: true,
      },
    ],
    formatting_json: {
      wi_format: '{0}',
      trim_spaces: true,
    },
    version: 1,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    ...overrides,
  }
}

function renderPlazaPage() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  })
  const invalidateSpy = vi.spyOn(queryClient, 'invalidateQueries')
  const utils = render(
    <QueryClientProvider client={queryClient}>
      <PlazaPage />
    </QueryClientProvider>,
  )
  return { ...utils, queryClient, invalidateSpy }
}

describe('PlazaPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useAuthStore.getState().clearSession()
    useAuthStore.getState().closeAuthModal()

    mockedFetchWorldBooks.mockResolvedValue({
      items: [buildWorldBookSummary()],
      total: 1,
      page: 1,
      page_size: 12,
      has_more: false,
    })
    mockedFetchPublicPresets.mockResolvedValue({
      items: [buildSystemPreset()],
    })

    Object.defineProperty(window, 'matchMedia', {
      writable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        matches: true,
        media: query,
        onchange: null,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        dispatchEvent: vi.fn(),
      })),
    })
  })

  afterEach(() => {
    cleanup()
  })

  it('renders public worldbooks, inspects entries in AdaptiveSheet, and clones worldbook with ordered entries when authenticated', async () => {
    const detail = buildWorldBookDetail()
    mockedFetchWorldBookDetail.mockResolvedValue(detail)
    mockedCreateWorldBook.mockResolvedValueOnce({
      ...detail,
      id: 'wb-cloned-01',
      name: '雾都赛博编年史（副本）',
      is_public: false,
      entries: [],
    })
    mockedCreateWorldBookEntry
      .mockResolvedValueOnce({ ...detail.entries![0]!, id: 'cloned-entry-1', world_book_id: 'wb-cloned-01' })
      .mockResolvedValueOnce({ ...detail.entries![1]!, id: 'cloned-entry-2', world_book_id: 'wb-cloned-01' })

    const { invalidateSpy } = renderPlazaPage()

    expect(screen.getByRole('heading', { name: '叙梦 Naro · 设定与预设广场' })).toBeTruthy()
    expect(await screen.findByText('雾都赛博编年史')).toBeTruthy()
    expect(screen.getByText('2 条')).toBeTruthy()
    expect(screen.getByText('8 轮')).toBeTruthy()
    expect(screen.getByText('3072')).toBeTruthy()
    expect(screen.getByText('递归扫描')).toBeTruthy()
    expect(screen.getByText('v5')).toBeTruthy()

    // 打开词条检视抽屉，校验词条标题、关键词胶囊、常驻标记、Token 消耗与正文
    fireEvent.click(screen.getByRole('button', { name: '检视词条' }))
    expect(await screen.findByText('霓虹教会律条')).toBeTruthy()
    expect(screen.getByText('霓虹教会')).toBeTruthy()
    expect(screen.getByText('圣光芯片')).toBeTruthy()
    expect(screen.getByText('常驻')).toBeTruthy()
    expect(screen.getByText('128 tok')).toBeTruthy()
    expect(screen.getByText(/凡植入圣光芯片者/)).toBeTruthy()
    expect(mockedFetchWorldBookDetail).toHaveBeenCalledWith(detail.id, expect.any(AbortSignal))

    // 关闭抽屉并切换到已登录状态执行一键克隆
    fireEvent.click(screen.getByRole('button', { name: '关闭面板' }))
    act(() => {
      useAuthStore.getState().setUser(buildMockUser())
    })

    fireEvent.click(screen.getByRole('button', { name: '一键克隆到我的世界书' }))

    await waitFor(() => {
      expect(mockedCreateWorldBook).toHaveBeenCalledWith({
        name: '雾都赛博编年史（副本）',
        description: detail.description,
        is_public: false,
        scan_depth: 8,
        token_budget: 3072,
        recursive_scan: true,
        max_recursion_depth: 2,
      })
    })

    await waitFor(() => {
      expect(mockedCreateWorldBookEntry).toHaveBeenCalledTimes(2)
    })
    expect(mockedCreateWorldBookEntry.mock.calls[0]).toEqual([
      'wb-cloned-01',
      expect.objectContaining({ title: '霓虹教会律条', constant: true, keys: ['霓虹教会', '圣光芯片'] }),
    ])
    expect(mockedCreateWorldBookEntry.mock.calls[1]).toEqual([
      'wb-cloned-01',
      expect.objectContaining({ title: '雾港黑市法则', constant: false, keys: ['雾港', '义体交易'] }),
    ])
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: queryKeys.worldbooks() })
    expect(toast.success).toHaveBeenCalledWith(expect.stringContaining('雾都赛博编年史（副本）'))
  })

  it('switches to system presets tab, inspects structure, guards unauthenticated clone, and calls createTavernPreset when signed in', async () => {
    const preset = buildSystemPreset()
    mockedCreateTavernPreset.mockResolvedValueOnce({
      ...preset,
      id: 'preset-user-01',
      scope: 'user',
      owner_user_id: '99999999-9999-4999-8999-999999999999',
      name: '电影级慢热叙事预设（我的副本）',
      is_default: false,
    })

    const { invalidateSpy } = renderPlazaPage()
    await screen.findByText('雾都赛博编年史')

    fireEvent.click(screen.getByRole('tab', { name: /酒馆预设广场/ }))

    expect(await screen.findByText('电影级慢热叙事预设')).toBeTruthy()
    expect(screen.getByText('默认推荐')).toBeTruthy()
    expect(screen.getByText('0.92')).toBeTruthy()
    expect(screen.getByText('0.9')).toBeTruthy()
    expect(screen.getByText('4096')).toBeTruthy()
    expect(screen.getByText('提示词槽位 2 个')).toBeTruthy()
    expect(screen.getByText('正则脚本 1 条')).toBeTruthy()

    // 打开结构检视抽屉确认采样参数与提示词槽位摘要
    fireEvent.click(screen.getByRole('button', { name: '检视结构' }))
    expect(await screen.findByText('核心叙事主指令')).toBeTruthy()
    expect(screen.getByText('节奏约束')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '关闭面板' }))

    // 未登录点击克隆唤起登录弹窗且不触发写请求
    fireEvent.click(screen.getByRole('button', { name: '克隆为个人预设' }))
    expect(useAuthStore.getState().authModalOpen).toBe(true)
    expect(useAuthStore.getState().authModalMode).toBe('login')
    expect(mockedCreateTavernPreset).not.toHaveBeenCalled()

    // 登录后再次点击克隆，验证调用 createTavernPreset 并失效个人预设缓存
    act(() => {
      useAuthStore.getState().setUser(buildMockUser())
      useAuthStore.getState().closeAuthModal()
    })

    fireEvent.click(screen.getByRole('button', { name: '克隆为个人预设' }))

    await waitFor(() => {
      expect(mockedCreateTavernPreset).toHaveBeenCalledWith({
        name: '电影级慢热叙事预设（我的副本）',
        description: preset.description,
        is_default: false,
        sampling_params_json: preset.sampling_params_json,
        prompts_json: preset.prompts_json,
        prompt_order_json: preset.prompt_order_json,
        regex_scripts_json: preset.regex_scripts_json,
        formatting_json: preset.formatting_json,
      })
    })
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: queryKeys.presets() })
    expect(toast.success).toHaveBeenCalledWith(expect.stringContaining('电影级慢热叙事预设（我的副本）'))
  })

  it('supports debounced search on public worldbooks and guards unauthenticated worldbook clone', async () => {
    renderPlazaPage()
    await screen.findByText('雾都赛博编年史')

    // 未登录点击克隆世界书仅唤起登录弹窗，不拉取详情也不发起创建
    fireEvent.click(screen.getByRole('button', { name: '一键克隆到我的世界书' }))
    expect(useAuthStore.getState().authModalOpen).toBe(true)
    expect(mockedFetchWorldBookDetail).not.toHaveBeenCalled()
    expect(mockedCreateWorldBook).not.toHaveBeenCalled()

    const searchBox = screen.getByRole('searchbox', { name: '搜索公开世界书' })
    fireEvent.change(searchBox, { target: { value: '星际' } })

    await waitFor(
      () => {
        expect(mockedFetchWorldBooks.mock.calls.at(-1)?.[0]).toMatchObject({
          scope: 'public',
          keyword: '星际',
          page: 1,
        })
      },
      { timeout: 1000 },
    )
  })
})
