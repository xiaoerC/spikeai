import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useParams } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { HistoryPage } from '@/features/history/HistoryPage'
import {
  deleteChatSession,
  fetchChatSessionActivity,
  fetchChatSessions,
  updateChatSession,
} from '@/services/chatSessionApi'
import { useAuthStore } from '@/stores/authStore'
import type { ApiSchema } from '@/types/api'

vi.mock('@/services/chatSessionApi', () => ({
  fetchChatSessionActivity: vi.fn(),
  fetchChatSessions: vi.fn(),
  updateChatSession: vi.fn(),
  deleteChatSession: vi.fn(),
}))

const mockedFetchActivity = vi.mocked(fetchChatSessionActivity)
const mockedFetchSessions = vi.mocked(fetchChatSessions)
const mockedUpdateSession = vi.mocked(updateChatSession)
const mockedDeleteSession = vi.mocked(deleteChatSession)

function ChatRouteStub() {
  const { sessionId } = useParams()
  return <div>已进入剧场：{sessionId}</div>
}

function MarketRouteStub() {
  return <div>角色广场页</div>
}

function buildSession(
  overrides: Partial<ApiSchema<'ChatSessionSummaryData'>> = {},
): ApiSchema<'ChatSessionSummaryData'> {
  return {
    id: 'sess-alpha-01',
    character_id: 'char-01',
    title: '雨夜霓虹与机械歌姬的秘密',
    is_pinned: false,
    is_archived: false,
    message_count: 28,
    mounted_worldbook_ids: ['wb-1'],
    last_message_at: new Date().toISOString(),
    created_at: '2026-04-01T10:00:00Z',
    updated_at: new Date().toISOString(),
    character: {
      id: 'char-01',
      name: '赛博歌姬·洛汐',
      avatar_url: '',
      category: 'sci-fi',
      tagline: '在霓虹雨夜守护失落旋律的机械人偶',
    },
    ...overrides,
  }
}

function buildActivity(
  overrides: Partial<ApiSchema<'ChatSessionActivityData'>> = {},
): ApiSchema<'ChatSessionActivityData'> {
  return {
    total_sessions: 7,
    active_sessions: 5,
    archived_sessions: 2,
    week_total_messages: 42,
    daily_counts: [
      { day: '2026-04-06', message_count: 0 },
      { day: '2026-04-07', message_count: 4 },
      { day: '2026-04-08', message_count: 8 },
      { day: '2026-04-09', message_count: 3 },
      { day: '2026-04-10', message_count: 12 },
      { day: '2026-04-11', message_count: 6 },
      { day: '2026-04-12', message_count: 9 },
    ],
    latest_session: buildSession(),
    ...overrides,
  }
}

const MOCK_USER: ApiSchema<'UserProfileData'> = {
  user_id: 'user-01',
  email: 'player@naro.test',
  username: '夜航叙梦人',
  is_custom_username: true,
  avatar_url: '',
  bio: '',
  invite_code: 'NARO1234',
  vip_level: 0,
  player_level: 3,
  player_xp: 900,
  creator_level: 1,
  creator_xp: 0,
  badges: [],
  star_coins: 500,
  moon_gems: 10,
  created_at: '2026-01-01T00:00:00Z',
}

function renderHistoryPage() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/history']}>
        <Routes>
          <Route path="/history" element={<HistoryPage />} />
          <Route path="/chat/:sessionId" element={<ChatRouteStub />} />
          <Route path="/" element={<MarketRouteStub />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('HistoryPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useAuthStore.setState({
      accessToken: null,
      refreshToken: null,
      user: null,
      hydrated: true,
      authModalOpen: false,
      authModalMode: 'login',
    })
  })

  afterEach(() => {
    cleanup()
  })

  it('未登录态展示登录引导并可唤起 AuthModal，不发起鉴权接口请求', () => {
    renderHistoryPage()

    expect(screen.getByText('登录后查看你的全部历史对话')).toBeTruthy()
    const loginButton = screen.getByRole('button', { name: /立即登录/ })
    fireEvent.click(loginButton)

    expect(useAuthStore.getState().authModalOpen).toBe(true)
    expect(useAuthStore.getState().authModalMode).toBe('login')
    expect(mockedFetchActivity).not.toHaveBeenCalled()
    expect(mockedFetchSessions).not.toHaveBeenCalled()
  })

  it('渲染「最近 · 上次停在这里」续玩 Hero 与 7 日柱状图数据，并支持点击续玩直达剧场', async () => {
    const latest = buildSession({ id: 'sess-resume-99', title: '星港终章：雾中回声', message_count: 64 })
    mockedFetchActivity.mockResolvedValue(buildActivity({ latest_session: latest }))
    mockedFetchSessions.mockResolvedValue({
      items: [latest],
      total: 1,
      page: 1,
      page_size: 20,
      has_more: false,
    })

    useAuthStore.setState({
      accessToken: 'token-valid',
      user: MOCK_USER,
      hydrated: true,
    })

    renderHistoryPage()

    expect(await screen.findByText('最近 · 上次停在这里')).toBeTruthy()
    expect(screen.getByRole('heading', { name: '星港终章：雾中回声' })).toBeTruthy()
    expect(screen.getByText('本周对话')).toBeTruthy()
    expect(screen.getByText('42')).toBeTruthy()
    expect(screen.getByText('活跃 5 · 归档 2')).toBeTruthy()

    const chart = screen.getByRole('list', { name: '本周对话 7 日活跃柱状图' })
    const bars = within(chart).getAllByRole('listitem')
    expect(bars).toHaveLength(7)
    expect(within(chart).getByText('04/06')).toBeTruthy()
    expect(within(chart).getByText('04/12')).toBeTruthy()
    expect(bars.at(-1)?.getAttribute('data-today')).toBe('true')
    for (const bar of bars) {
      expect(bar.getAttribute('style')).toBeNull()
    }

    fireEvent.click(screen.getByRole('button', { name: /继续上次剧场/ }))
    expect(await screen.findByText('已进入剧场：sess-resume-99')).toBeTruthy()
  })

  it('支持在时间线与海报网格双视图间切换，海报网格点击继续对话可正常导航', async () => {
    const pinnedSession = buildSession({
      id: 'sess-grid-01',
      title: '古堡钟声与黑曜石契约',
      is_pinned: true,
      character: {
        id: 'char-02',
        name: '守夜公爵·阿兰',
        avatar_url: '',
        category: 'fantasy',
        tagline: '在永夜古堡守护契约的冷峻伯爵',
      },
    })

    mockedFetchActivity.mockResolvedValue(buildActivity({ latest_session: null, week_total_messages: 10 }))
    mockedFetchSessions.mockResolvedValue({
      items: [pinnedSession],
      total: 1,
      page: 1,
      page_size: 20,
      has_more: false,
    })

    useAuthStore.setState({
      accessToken: 'token-valid',
      user: MOCK_USER,
      hydrated: true,
    })

    renderHistoryPage()

    expect(await screen.findByText('古堡钟声与黑曜石契约')).toBeTruthy()
    expect(screen.getByText('开启你的第一场沉浸剧场')).toBeTruthy()

    const viewSwitch = screen.getByRole('group', { name: '切换列表与海报网格视图' })
    const gridButton = within(viewSwitch).getByRole('button', { name: /海报网格/ })
    const timelineButton = within(viewSwitch).getByRole('button', { name: /时间线/ })

    fireEvent.click(gridButton)
    expect(gridButton.getAttribute('aria-pressed')).toBe('true')
    const posterArticle = screen.getByRole('article')
    expect(posterArticle.className).toContain('aspect-[3/4]')
    expect(within(posterArticle).getByText('置顶')).toBeTruthy()
    expect(within(posterArticle).getByText('守夜公爵·阿兰')).toBeTruthy()

    fireEvent.click(timelineButton)
    expect(timelineButton.getAttribute('aria-pressed')).toBe('true')
    expect(screen.queryByRole('article')).toBeNull()

    fireEvent.click(gridButton)
    const posterCard = screen.getByRole('article')
    fireEvent.click(within(posterCard).getByRole('button', { name: '继续对话' }))
    expect(await screen.findByText('已进入剧场：sess-grid-01')).toBeTruthy()
  })

  it('切换归档状态胶囊并执行置顶更新时同步失效会话列表与活跃概览缓存', async () => {
    const activeSession = buildSession({ id: 'sess-act-1', title: '未归档剧场', is_archived: false })
    const archivedSession = buildSession({ id: 'sess-arc-2', title: '已完结收藏剧场', is_archived: true })

    mockedFetchActivity.mockResolvedValue(buildActivity({ latest_session: activeSession }))
    mockedFetchSessions.mockImplementation(async (params) => ({
      items: params?.include_archived ? [activeSession, archivedSession] : [activeSession],
      total: params?.include_archived ? 2 : 1,
      page: 1,
      page_size: 20,
      has_more: false,
    }))
    mockedUpdateSession.mockResolvedValue({
      ...activeSession,
      is_pinned: true,
      branches: [],
      control_panel: null,
      narrative_state: null,
    })
    mockedDeleteSession.mockResolvedValue({ deleted: true, target_id: activeSession.id })

    useAuthStore.setState({
      accessToken: 'token-valid',
      user: MOCK_USER,
      hydrated: true,
    })

    renderHistoryPage()

    expect(await screen.findByRole('link', { name: '未归档剧场' })).toBeTruthy()
    expect(screen.queryByRole('link', { name: '已完结收藏剧场' })).toBeNull()

    const statusGroup = screen.getByRole('group', { name: '按会话归档状态筛选' })
    fireEvent.click(within(statusGroup).getByRole('button', { name: '仅看已归档' }))

    expect(await screen.findByRole('link', { name: '已完结收藏剧场' })).toBeTruthy()
    expect(screen.queryByRole('link', { name: '未归档剧场' })).toBeNull()

    fireEvent.click(within(statusGroup).getByRole('button', { name: '活跃会话' }))
    expect(await screen.findByRole('link', { name: '未归档剧场' })).toBeTruthy()

    const activityCallsBefore = mockedFetchActivity.mock.calls.length
    fireEvent.click(screen.getByRole('button', { name: '置顶会话' }))

    await waitFor(() => {
      expect(mockedUpdateSession).toHaveBeenCalledWith('sess-act-1', { is_pinned: true })
      expect(mockedFetchActivity.mock.calls.length).toBeGreaterThan(activityCallsBefore)
    })
  })
})
