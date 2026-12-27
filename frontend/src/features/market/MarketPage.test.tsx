import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MarketPage } from '@/features/market/MarketPage'
import { fetchCharacters } from '@/services/characterApi'
import { useAuthStore } from '@/stores/authStore'
import type { ApiSchema } from '@/types/api'

vi.mock('@/services/characterApi', () => ({
  fetchCharacters: vi.fn(),
}))

const mockedFetchCharacters = vi.mocked(fetchCharacters)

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
        <MarketPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('MarketPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useAuthStore.getState().clearSession()
    useAuthStore.getState().closeAuthModal()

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

  it('renders 3:4 character poster cards with capped tags, metrics, and detail link', async () => {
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
    expect(screen.getByText('在霓虹雨夜守护失落旋律的机械人偶')).toBeTruthy()
    expect(screen.getByText('@林雾')).toBeTruthy()
    expect(screen.getByText('4.8')).toBeTruthy()
    expect(screen.getByText('1.5k')).toBeTruthy()

    // 单张海报卡最多展示 2 枚标签
    expect(screen.getByText('赛博朋克')).toBeTruthy()
    expect(screen.getByText('世界书')).toBeTruthy()
    expect(screen.queryByText('多结局')).toBeNull()

    const link = screen.getByRole('link', { name: /赛博歌姬·洛汐/ })
    expect(link.getAttribute('href')).toBe(`/characters/${item.id}`)
    const article = link.querySelector('article')
    expect(article?.className).toContain('aspect-[3/4]')
  })

  it('cycles tri-state tag filter between ignore, include, and exclude and passes params to API', async () => {
    mockedFetchCharacters.mockResolvedValue({
      items: [buildCharacterItem()],
      total: 1,
      page: 1,
      page_size: 20,
      has_more: false,
    })

    renderMarketPage()
    await screen.findByText('赛博歌姬·洛汐')

    fireEvent.click(screen.getByRole('button', { name: /标签筛选/ }))

    const cyberTag = await screen.findByRole('button', { name: '赛博朋克：忽略' })
    fireEvent.click(cyberTag)
    expect(cyberTag.getAttribute('data-tag-state')).toBe('include')

    const cthulhuTag = screen.getByRole('button', { name: '克苏鲁：忽略' })
    fireEvent.click(cthulhuTag)
    expect(cthulhuTag.getAttribute('data-tag-state')).toBe('include')
    fireEvent.click(cthulhuTag)
    expect(cthulhuTag.getAttribute('data-tag-state')).toBe('exclude')

    // 验证第三次点击回到 ignore
    const campusTag = screen.getByRole('button', { name: '校园日常：忽略' })
    fireEvent.click(campusTag)
    fireEvent.click(campusTag)
    fireEvent.click(campusTag)
    expect(campusTag.getAttribute('data-tag-state')).toBe('ignore')

    // 添加自定义排除标签
    const customInput = screen.getByPlaceholderText(/输入任意标签名/)
    fireEvent.change(customInput, { target: { value: '机甲' } })
    fireEvent.click(screen.getByRole('button', { name: '排除' }))

    fireEvent.click(screen.getByRole('button', { name: /应用筛选/ }))

    await waitFor(() => {
      const lastCallArgs = mockedFetchCharacters.mock.calls.at(-1)?.[0]
      expect(lastCallArgs).toMatchObject({
        include_tags: ['赛博朋克'],
        exclude_tags: ['克苏鲁', '机甲'],
        page: 1,
      })
    })
  })

  it('renders empty state when no characters match and resets filters cleanly', async () => {
    mockedFetchCharacters.mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      has_more: false,
    })

    renderMarketPage(['/?q=不存在的角色'])

    expect(await screen.findByText('未找到符合筛选条件的角色')).toBeTruthy()
    const clearBtn = screen.getByRole('button', { name: '清除筛选' })
    fireEvent.click(clearBtn)

    await waitFor(() => {
      const lastCallArgs = mockedFetchCharacters.mock.calls.at(-1)?.[0]
      expect(lastCallArgs?.keyword).toBeUndefined()
    })
  })

  it('renders error alert and retries fetching when retry button is clicked', async () => {
    mockedFetchCharacters.mockRejectedValueOnce(new Error('广场接口暂时不可用')).mockResolvedValueOnce({
      items: [buildCharacterItem({ name: '重试后出现的星穹骑士' })],
      total: 1,
      page: 1,
      page_size: 20,
      has_more: false,
    })

    renderMarketPage()

    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.getByText('广场接口暂时不可用')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: '重试' }))

    expect(await screen.findByText('重试后出现的星穹骑士')).toBeTruthy()
    expect(mockedFetchCharacters).toHaveBeenCalledTimes(2)
  })

  it('opens login modal when unauthenticated user clicks only-following toggle and focuses search on custom event', async () => {
    mockedFetchCharacters.mockResolvedValue({
      items: [buildCharacterItem()],
      total: 1,
      page: 1,
      page_size: 20,
      has_more: false,
    })

    renderMarketPage()
    await screen.findByText('赛博歌姬·洛汐')

    fireEvent.click(screen.getByRole('button', { name: '仅看关注' }))
    expect(useAuthStore.getState().authModalOpen).toBe(true)
    expect(useAuthStore.getState().authModalMode).toBe('login')
    expect(mockedFetchCharacters).toHaveBeenCalledTimes(1)

    window.dispatchEvent(new CustomEvent('naro:focus-market-search'))
    const searchInput = screen.getByRole('searchbox', { name: '搜索角色名称或简介' })
    expect(document.activeElement).toBe(searchInput)
  })
})
