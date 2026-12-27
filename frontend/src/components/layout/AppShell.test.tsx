import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AppShell } from '@/components/layout/AppShell'
import { fetchCharacterMarketSummary, fetchCharacters } from '@/services/characterApi'
import { fetchWalletBalance } from '@/services/userWalletApi'
import { useAuthStore } from '@/stores/authStore'
import { useUiStore } from '@/stores/uiStore'
import type { ApiSchema } from '@/types/api'

vi.mock('@/services/characterApi', () => ({
  fetchCharacters: vi.fn(),
  fetchCharacterMarketSummary: vi.fn(),
}))

vi.mock('@/services/userWalletApi', () => ({
  fetchWalletBalance: vi.fn(),
}))

const mockedFetchCharacters = vi.mocked(fetchCharacters)
const mockedFetchSummary = vi.mocked(fetchCharacterMarketSummary)
const mockedFetchWallet = vi.mocked(fetchWalletBalance)

function buildCharacterItem(overrides: Partial<ApiSchema<'CharacterListItem'>> = {}): ApiSchema<'CharacterListItem'> {
  return {
    id: '11111111-1111-4111-8111-111111111111',
    creator_id: '22222222-2222-4222-8222-222222222222',
    creator_name: '林雾',
    creator_avatar_url: '',
    name: '雾港守夜人·林渊',
    tagline: '在永恒细雨的工业港湾整理匿名来信',
    category: 'suspense',
    avatar_url: '',
    tags: ['悬疑推理', '世界书'],
    spec_version: 'v3',
    is_nsfw: false,
    status: 'published',
    metrics: {
      average_rating: 4.8,
      chat_count: 680,
      hot_score: 9640,
      like_count: 320,
      favorite_count: 180,
      comment_count: 24,
      message_count: 8900,
      rating_count: 52,
      rating_sum: 250,
      tip_total_coins: 1200,
      view_count: 5400,
    },
    published_at: '2026-01-01T00:00:00Z',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    ...overrides,
  }
}

function LocationProbe() {
  const location = useLocation()
  return (
    <div>
      <output data-testid="location-probe">
        {location.pathname}
        {location.search}
      </output>
      <input aria-label="页面内输入框" />
    </div>
  )
}

function renderAppShell(initialEntries: string[] = ['/']) {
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
          <Route element={<AppShell />}>
            <Route path="*" element={<LocationProbe />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('AppShell', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    window.localStorage.clear()
    useUiStore.getState().resetUiLayout()
    useUiStore.getState().resetPreferences()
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

    mockedFetchWallet.mockResolvedValue({
      user_id: '22222222-2222-4222-8222-222222222222',
      star_coins: 500,
      moon_gems: 10,
      version: 1,
      checked_in_today: false,
      consecutive_checkin_days: 1,
    })

    mockedFetchSummary.mockResolvedValue({
      total_count: 120,
      story_count: 90,
      nsfw_count: 30,
      hot_tags: [
        { tag: '赛博朋克', count: 42 },
        { tag: '悬疑推理', count: 28 },
      ],
    })

    mockedFetchCharacters.mockImplementation(async (params) => {
      if (params?.keyword) {
        return {
          items: [
            buildCharacterItem({
              id: '33333333-3333-4333-8333-333333333333',
              name: '星穹观测者·洛璃',
              creator_name: '白夜',
            }),
          ],
          total: 1,
          page: 1,
          page_size: 6,
          has_more: false,
        }
      }
      return {
        items: [
          buildCharacterItem(),
          buildCharacterItem({
            id: '44444444-4444-4444-8444-444444444444',
            name: '赛博歌姬·洛汐',
            creator_name: '赤潮',
          }),
        ],
        total: 2,
        page: 1,
        page_size: 6,
        has_more: false,
      }
    })
  })

  afterEach(() => {
    cleanup()
  })

  it('opens SearchCommandModal on "/" shortcut, displays hot tags & characters, debounces search, and navigates on Enter or tag click', async () => {
    renderAppShell(['/profile'])

    fireEvent.keyDown(window, { key: '/' })

    expect(await screen.findByRole('heading', { name: '全局搜索角色与标签' })).toBeTruthy()
    expect(useUiStore.getState().searchCommandOpen).toBe(true)

    expect(await screen.findByText('#赛博朋克')).toBeTruthy()
    expect(screen.getByText('#悬疑推理')).toBeTruthy()
    expect(await screen.findByText('雾港守夜人·林渊')).toBeTruthy()
    expect(screen.getByText('赛博歌姬·洛汐')).toBeTruthy()

    const searchInput = screen.getByRole('searchbox', { name: '全局搜索角色或标签' })
    await waitFor(() => {
      expect(document.activeElement).toBe(searchInput)
    })

    fireEvent.change(searchInput, { target: { value: '星穹' } })

    expect(await screen.findByText('星穹观测者·洛璃')).toBeTruthy()
    expect(mockedFetchCharacters).toHaveBeenCalledWith(
      { keyword: '星穹', page: 1, page_size: 6 },
      expect.any(AbortSignal),
    )

    fireEvent.submit(searchInput.closest('form')!)
    await waitFor(() => {
      expect(useUiStore.getState().searchCommandOpen).toBe(false)
      expect(screen.getByTestId('location-probe').textContent).toBe(`/?q=${encodeURIComponent('星穹')}`)
    })

    fireEvent.click(screen.getByRole('button', { name: '全局快捷搜索（按 / 键）' }))
    const tagButton = await screen.findByRole('button', { name: /#赛博朋克/ })
    fireEvent.click(tagButton)

    await waitFor(() => {
      expect(useUiStore.getState().searchCommandOpen).toBe(false)
      expect(screen.getByTestId('location-probe').textContent).toBe(`/?tag=${encodeURIComponent('赛博朋克')}`)
    })
  })

  it('ignores "/" shortcut when typing in an editable element or while auth modal is open', () => {
    renderAppShell(['/'])

    const pageInput = screen.getByLabelText('页面内输入框')
    fireEvent.keyDown(pageInput, { key: '/' })
    expect(useUiStore.getState().searchCommandOpen).toBe(false)

    act(() => {
      useAuthStore.getState().openAuthModal('login')
    })
    fireEvent.keyDown(window, { key: '/' })
    expect(useUiStore.getState().searchCommandOpen).toBe(false)
  })

  it('opens UserPreferencesModal from gear button and persists preference updates to useUiStore and localStorage', async () => {
    renderAppShell(['/'])

    const sidebar = screen.getByRole('complementary', { name: '主导航侧边栏' })
    fireEvent.click(within(sidebar).getByRole('button', { name: '全局偏好设置' }))

    expect(await screen.findByRole('heading', { name: '全局偏好设置' })).toBeTruthy()
    expect(useUiStore.getState().preferencesOpen).toBe(true)

    fireEvent.click(screen.getByRole('button', { name: /^全年龄剧情卡/ }))
    fireEvent.click(screen.getByRole('button', { name: /舒适/ }))
    fireEvent.click(screen.getByRole('button', { name: /深邃/ }))
    fireEvent.click(screen.getByRole('switch', { name: '自动语音播报' }))

    expect(useUiStore.getState().preferences).toEqual({
      contentZone: 'story',
      readerFontScale: 'comfortable',
      backdropDimmer: 'deep',
      autoPlayTts: true,
    })

    const storedRaw = window.localStorage.getItem('naro_user_preferences_v2')
    expect(storedRaw).toBeTruthy()
    expect(JSON.parse(storedRaw!)).toEqual({
      contentZone: 'story',
      readerFontScale: 'comfortable',
      backdropDimmer: 'deep',
      autoPlayTts: true,
    })

    fireEvent.click(screen.getByRole('button', { name: '恢复默认偏好' }))
    expect(useUiStore.getState().preferences).toEqual({
      contentZone: 'all',
      readerFontScale: 'standard',
      backdropDimmer: 'balanced',
      autoPlayTts: false,
    })

    fireEvent.click(screen.getByRole('button', { name: '完成' }))
    await waitFor(() => {
      expect(useUiStore.getState().preferencesOpen).toBe(false)
    })
  })

  it('highlights the History navigation item on /character-cards route alias', () => {
    renderAppShell(['/character-cards'])

    const sidebar = screen.getByRole('complementary', { name: '主导航侧边栏' })
    const desktopHistoryBtn = within(sidebar).getByRole('button', { name: '历史' })
    const desktopDiscoverBtn = within(sidebar).getByRole('button', { name: '发现' })
    expect(desktopHistoryBtn.getAttribute('aria-current')).toBe('page')
    expect(desktopDiscoverBtn.getAttribute('aria-current')).toBeNull()

    const mobileNav = screen.getByRole('navigation', { name: '移动端底部导航' })
    const mobileHistoryBtn = within(mobileNav).getByRole('button', { name: '历史' })
    expect(mobileHistoryBtn.getAttribute('aria-current')).toBe('page')
  })

  it('defaults desktop sidebar to 64px icon rail on /chat/:sessionId and supports temporary expansion', () => {
    renderAppShell(['/chat/session-42'])

    const sidebar = screen.getByRole('complementary', { name: '主导航侧边栏' })
    expect(sidebar.getAttribute('data-rail-mode')).toBe('icon')
    expect(sidebar.className).toContain('xl:w-16')

    fireEvent.click(within(sidebar).getByRole('button', { name: '展开侧边栏' }))
    expect(sidebar.getAttribute('data-rail-mode')).toBe('expanded')
    expect(sidebar.className).toContain('xl:w-56')
    expect(useUiStore.getState().sidebarCollapsed).toBe(false)

    fireEvent.click(within(sidebar).getByRole('button', { name: '发现' }))
    expect(screen.getByTestId('location-probe').textContent).toBe('/')
    expect(sidebar.getAttribute('data-rail-mode')).toBe('expanded')
  })
})
