import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MarketPage } from '@/features/market/MarketPage'
import { fetchCharacterMarketSummary, fetchCharacters } from '@/services/characterApi'
import { createChatSession } from '@/services/chatSessionApi'
import { useAuthStore } from '@/stores/authStore'
import { useUiStore } from '@/stores/uiStore'
import type { ApiSchema } from '@/types/api'

vi.mock('@/services/characterApi', () => ({
  fetchCharacters: vi.fn(),
  fetchCharacterMarketSummary: vi.fn(),
}))

vi.mock('@/services/chatSessionApi', () => ({
  createChatSession: vi.fn(),
}))

const mockedFetchCharacters = vi.mocked(fetchCharacters)
const mockedFetchSummary = vi.mocked(fetchCharacterMarketSummary)
const mockedCreateChatSession = vi.mocked(createChatSession)

function buildCharacterItem(overrides: Partial<ApiSchema<'CharacterListItem'>> = {}): ApiSchema<'CharacterListItem'> {
  return {
    id: '11111111-1111-4111-8111-111111111111',
    creator_id: '22222222-2222-4222-8222-222222222222',
    creator_name: '林雾',
    creator_avatar_url: '',
    name: '赛博歌姬·洛汐',
    tagline: '在霓虹雨夜守护失落旋律的机械人偶',
    category: 'sci-fi',
    avatar_url: '',
    tags: ['赛博朋克', '世界书', '多结局', '慢热长线'],
    spec_version: 'v3',
    is_nsfw: false,
    status: 'published',
    metrics: {
      average_rating: 4.8,
      chat_count: 1520,
      hot_score: 9840,
      like_count: 420,
      favorite_count: 210,
      comment_count: 35,
      message_count: 12000,
      rating_count: 68,
      rating_sum: 326,
      tip_total_coins: 500,
      view_count: 9000,
    },
    published_at: '2026-01-01T00:00:00Z',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    ...overrides,
  }
}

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

function buildMockSummary(): ApiSchema<'CharacterMarketSummaryData'> {
  return {
    story_count: 42,
    nsfw_count: 18,
    total_count: 60,
    hot_tags: [
      { tag: '剧情', count: 28 },
      { tag: '世界书', count: 19 },
      { tag: '纯爱', count: 15 },
    ],
  }
}

function renderMarketPage(initialEntries: string[] = ['/']) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={initialEntries}>
        <Routes>
          <Route path="/" element={<MarketPage />} />
          <Route path="/chat/:id" element={<div>对话剧场页面</div>} />
          <Route path="/studio" element={<div>创作者工坊页面</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('MarketPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useAuthStore.getState().clearSession()
    useAuthStore.getState().closeAuthModal()
    useUiStore.getState().resetPreferences()

    mockedFetchSummary.mockResolvedValue(buildMockSummary())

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

  it('renders zone strip counts, 3:4 poster cards with capped clickable tags, metrics, overflow badge, and non-nested link', async () => {
    const item = buildCharacterItem()
    mockedFetchCharacters.mockResolvedValueOnce({
      items: [item],
      total: 1,
      page: 1,
      page_size: 20,
      has_more: false,
    })

    renderMarketPage()

    expect(screen.getByRole('heading', { name: /叙梦 Naro/ })).toBeTruthy()
    expect(await screen.findByText('赛博歌姬·洛汐')).toBeTruthy()
    expect(await screen.findByText('42 张')).toBeTruthy()
    expect(screen.getByText('18 张')).toBeTruthy()
    expect(screen.getByText('60 张')).toBeTruthy()

    expect(screen.getByText('在霓虹雨夜守护失落旋律的机械人偶')).toBeTruthy()
    expect(screen.getByText('@林雾')).toBeTruthy()
    expect(screen.getByText('9.8k')).toBeTruthy()
    expect(screen.getByText('1.5k')).toBeTruthy()
    expect(screen.getByText('1.20万')).toBeTruthy()
    expect(screen.getByText('4.8')).toBeTruthy()

    // 单张海报卡最多展示 2 枚标签并附 +2 溢出角标
    expect(screen.getByRole('button', { name: '#赛博朋克' })).toBeTruthy()
    expect(screen.getAllByRole('button', { name: '#世界书' }).length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('+2')).toBeTruthy()
    expect(screen.queryByText('#多结局')).toBeNull()

    const link = screen.getByRole('link', { name: /赛博歌姬·洛汐/ })
    expect(link.getAttribute('href')).toBe(`/characters/${item.id}`)
    // 背景链接内零嵌套按钮，保证无 HTML 交互嵌套违规
    expect(link.querySelector('button')).toBeNull()
    expect(link.closest('article')?.className).toContain('aspect-[3/4]')
  })

  it('switches between story and nsfw content zones and toggles back to all on second click', async () => {
    mockedFetchCharacters.mockResolvedValue({
      items: [buildCharacterItem()],
      total: 1,
      page: 1,
      page_size: 20,
      has_more: false,
    })

    renderMarketPage()
    await screen.findByText('赛博歌姬·洛汐')

    const storyBtn = screen.getByRole('button', { name: /剧情卡/ })
    fireEvent.click(storyBtn)
    await waitFor(() => {
      expect(mockedFetchCharacters.mock.calls.at(-1)?.[0]).toMatchObject({ is_nsfw: false, page: 1 })
    })

    // 再次点击已选中的剧情卡切回全部分区
    fireEvent.click(storyBtn)
    await waitFor(() => {
      expect(mockedFetchCharacters.mock.calls.at(-1)?.[0]?.is_nsfw).toBeUndefined()
    })

    const nsfwBtn = screen.getByRole('button', { name: /绅士卡/ })
    fireEvent.click(nsfwBtn)
    await waitFor(() => {
      expect(mockedFetchCharacters.mock.calls.at(-1)?.[0]).toMatchObject({ is_nsfw: true, page: 1 })
    })
  })

  it('guards only_favorited for unauthenticated users and passes only_favorited=true when signed in', async () => {
    mockedFetchCharacters.mockResolvedValue({
      items: [buildCharacterItem()],
      total: 1,
      page: 1,
      page_size: 20,
      has_more: false,
    })

    renderMarketPage()
    await screen.findByText('赛博歌姬·洛汐')

    // 未登录点击只看收藏仅呼起登录弹窗，不发带 only_favorited 的请求
    fireEvent.click(screen.getByRole('button', { name: '只看收藏' }))
    expect(useAuthStore.getState().authModalOpen).toBe(true)
    expect(useAuthStore.getState().authModalMode).toBe('login')
    expect(mockedFetchCharacters).toHaveBeenCalledTimes(1)

    // 登录后开启只看收藏，正确下发 only_favorited: true
    act(() => {
      useAuthStore.getState().setUser(buildMockUser())
      useAuthStore.getState().closeAuthModal()
    })

    fireEvent.click(screen.getByRole('button', { name: '只看收藏' }))
    await waitFor(() => {
      expect(mockedFetchCharacters.mock.calls.at(-1)?.[0]).toMatchObject({
        only_favorited: true,
        page: 1,
      })
    })
  })

  it('filters directly when clicking a poster card #tag and initializes from ?tag= URL param', async () => {
    mockedFetchCharacters.mockResolvedValue({
      items: [buildCharacterItem()],
      total: 1,
      page: 1,
      page_size: 20,
      has_more: false,
    })

    renderMarketPage(['/?tag=古风'])

    const cardTitle = await screen.findByText('赛博歌姬·洛汐')
    expect(mockedFetchCharacters.mock.calls[0]?.[0]).toMatchObject({
      include_tags: ['古风'],
      page: 1,
    })

    const cardArticle = cardTitle.closest('article')
    expect(cardArticle).not.toBeNull()
    const cardTagBtn = within(cardArticle as HTMLElement).getByRole('button', { name: '#赛博朋克' })
    fireEvent.click(cardTagBtn)

    await waitFor(() => {
      expect(mockedFetchCharacters.mock.calls.at(-1)?.[0]).toMatchObject({
        include_tags: ['古风', '赛博朋克'],
        page: 1,
      })
    })
  })

  it('supports grouped tri-state tag filter, exact creator_name, and UUID validation in TagFilterSheet', async () => {
    mockedFetchCharacters.mockResolvedValue({
      items: [buildCharacterItem()],
      total: 1,
      page: 1,
      page_size: 20,
      has_more: false,
    })

    renderMarketPage()
    await screen.findByText('赛博歌姬·洛汐')

    fireEvent.click(screen.getByRole('button', { name: /^筛选/ }))

    const cyberTag = await screen.findByRole('button', { name: '赛博朋克：忽略' })
    fireEvent.click(cyberTag)
    expect(cyberTag.getAttribute('data-tag-state')).toBe('include')

    const cthulhuTag = screen.getByRole('button', { name: '克苏鲁：忽略' })
    fireEvent.click(cthulhuTag)
    expect(cthulhuTag.getAttribute('data-tag-state')).toBe('include')
    fireEvent.click(cthulhuTag)
    expect(cthulhuTag.getAttribute('data-tag-state')).toBe('exclude')

    // 第三次点击回到 ignore
    const campusTag = screen.getByRole('button', { name: '校园日常：忽略' })
    fireEvent.click(campusTag)
    fireEvent.click(campusTag)
    fireEvent.click(campusTag)
    expect(campusTag.getAttribute('data-tag-state')).toBe('ignore')

    // 添加自定义排除标签
    const tagSearchInput = screen.getByPlaceholderText(/搜索分组标签或输入自定义标签名/)
    fireEvent.change(tagSearchInput, { target: { value: '机甲' } })
    fireEvent.click(screen.getByRole('button', { name: '排除' }))

    // 填写精确创作者昵称与非法 UUID 校验
    const creatorInput = screen.getByLabelText('创作者昵称')
    fireEvent.change(creatorInput, { target: { value: '林雾' } })

    const uuidInput = screen.getByLabelText('角色卡 UUID')
    fireEvent.change(uuidInput, { target: { value: 'not-a-uuid' } })
    expect(screen.getByRole('alert').textContent).toContain('合法 UUID')
    const applyBtn = screen.getByRole('button', { name: /应用筛选/ })
    expect((applyBtn as HTMLButtonElement).disabled).toBe(true)

    fireEvent.change(uuidInput, { target: { value: '11111111-1111-4111-8111-111111111111' } })
    expect((applyBtn as HTMLButtonElement).disabled).toBe(false)
    fireEvent.click(applyBtn)

    await waitFor(() => {
      const lastCallArgs = mockedFetchCharacters.mock.calls.at(-1)?.[0]
      expect(lastCallArgs).toMatchObject({
        include_tags: ['赛博朋克'],
        exclude_tags: ['克苏鲁', '机甲'],
        creator_name: '林雾',
        character_id: '11111111-1111-4111-8111-111111111111',
        page: 1,
      })
    })
  })

  it('starts quick chat for authenticated users and accumulates pages on load more', async () => {
    const firstCard = buildCharacterItem()
    const secondCard = buildCharacterItem({
      id: '33333333-3333-4333-8333-333333333333',
      name: '星轨占卜师·薇拉',
    })

    mockedFetchCharacters
      .mockResolvedValueOnce({
        items: [firstCard],
        total: 2,
        page: 1,
        page_size: 20,
        has_more: true,
      })
      .mockResolvedValueOnce({
        items: [secondCard],
        total: 2,
        page: 2,
        page_size: 20,
        has_more: false,
      })

    mockedCreateChatSession.mockResolvedValueOnce({
      id: '44444444-4444-4444-8444-444444444444',
      character_id: firstCard.id,
      title: '与赛博歌姬·洛汐的对话',
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    })

    useAuthStore.getState().setUser(buildMockUser())
    renderMarketPage()

    expect(await screen.findByText('赛博歌姬·洛汐')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '加载更多' }))

    expect(await screen.findByText('星轨占卜师·薇拉')).toBeTruthy()
    expect(screen.getByText('赛博歌姬·洛汐')).toBeTruthy()
    expect(screen.getByText(/已到底/)).toBeTruthy()

    const quickChatButtons = screen.getAllByRole('button', { name: '立即对话' })
    fireEvent.click(quickChatButtons[0]!)

    await waitFor(() => {
      expect(mockedCreateChatSession).toHaveBeenCalledWith({ character_id: firstCard.id })
    })
    expect(await screen.findByText('对话剧场页面')).toBeTruthy()
  })

  it('renders empty state, error retry, unauthenticated only-following guard, and focuses search on custom event', async () => {
    mockedFetchCharacters
      .mockResolvedValueOnce({
        items: [],
        total: 0,
        page: 1,
        page_size: 20,
        has_more: false,
      })
      .mockRejectedValueOnce(new Error('广场接口暂时不可用'))
      .mockResolvedValueOnce({
        items: [buildCharacterItem({ name: '重试后出现的星穹骑士' })],
        total: 1,
        page: 1,
        page_size: 20,
        has_more: false,
      })

    renderMarketPage(['/?q=不存在的角色'])

    expect(await screen.findByText('未找到符合筛选条件的角色')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '清除筛选' }))

    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.getByText('广场接口暂时不可用')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: '重试' }))
    expect(await screen.findByText('重试后出现的星穹骑士')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: '仅看关注' }))
    expect(useAuthStore.getState().authModalOpen).toBe(true)

    window.dispatchEvent(new CustomEvent('naro:focus-market-search'))
    const searchInput = screen.getByRole('searchbox', { name: '搜索角色名称或简介' })
    expect(document.activeElement).toBe(searchInput)
  })
})
