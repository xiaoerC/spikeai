import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { CreatorProfilePage } from '@/features/creators/CreatorProfilePage'
import * as characterApi from '@/services/characterApi'
import * as chatSessionApi from '@/services/chatSessionApi'
import * as communityApi from '@/services/communityApi'
import { ApiBusinessError } from '@/services/http'
import { useAuthStore } from '@/stores/authStore'
import type { ApiSchema } from '@/types/api'

vi.mock('@/services/communityApi', () => ({
  fetchCreatorPublicProfile: vi.fn(),
}))

vi.mock('@/services/characterApi', () => ({
  toggleFollowCreator: vi.fn(),
}))

vi.mock('@/services/chatSessionApi', () => ({
  createChatSession: vi.fn(),
}))

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

const CREATOR_ID = '22222222-2222-4222-8222-222222222222'
const VIEWER_ID = '33333333-3333-4333-8333-333333333333'
const CHAR_HOT_ID = '11111111-1111-4111-8111-111111111111'
const CHAR_NEW_ID = '44444444-4444-4444-8444-444444444444'

function createMockUser(userId = VIEWER_ID): ApiSchema<'UserProfileData'> {
  return {
    user_id: userId,
    username: userId === CREATOR_ID ? '墨迹工坊' : '旅人甲',
    email: 'traveler@example.com',
    avatar_url: '',
    bio: '',
    badges: [],
    created_at: '2026-01-01T00:00:00Z',
    creator_level: 2,
    creator_xp: 120,
    invite_code: 'INVITE1',
    is_custom_username: true,
    moon_gems: 200,
    player_level: 3,
    player_xp: 260,
    star_coins: 1200,
    vip_level: 0,
  }
}

function createMockCharacter(overrides: Partial<ApiSchema<'CharacterListItem'>>): ApiSchema<'CharacterListItem'> {
  return {
    id: CHAR_HOT_ID,
    creator_id: CREATOR_ID,
    creator_name: '墨迹工坊',
    creator_avatar_url: '',
    name: '雾都守灯人·赛琳',
    tagline: '在永夜煤气灯下收拢遗失记忆的守灯人。',
    category: 'fantasy',
    avatar_url: '',
    tags: ['奇幻', '悬疑'],
    spec_version: 'v3',
    is_nsfw: false,
    status: 'published',
    metrics: {
      average_rating: 4.8,
      chat_count: 1500,
      comment_count: 42,
      favorite_count: 310,
      hot_score: 980,
      like_count: 620,
      message_count: 14500,
      rating_count: 85,
      rating_sum: 408,
      tip_total_coins: 2400,
      view_count: 8200,
    },
    published_at: '2026-01-10T08:00:00Z',
    created_at: '2026-01-10T08:00:00Z',
    updated_at: '2026-01-12T08:00:00Z',
    ...overrides,
  }
}

function createMockProfile(
  overrides?: Partial<ApiSchema<'CreatorPublicProfileData'>>,
): ApiSchema<'CreatorPublicProfileData'> {
  return {
    user_id: CREATOR_ID,
    username: '墨迹工坊',
    avatar_url: '',
    bio: '专注蒸汽朋克与东方诡谈长篇叙事角色卡创作。',
    creator_level: 6,
    player_level: 9,
    follower_count: 328,
    is_following: false,
    character_count: 2,
    total_chats: 2400,
    total_messages: 18500,
    total_likes: 940,
    total_tips: 3600,
    joined_at: '2025-11-18T10:00:00Z',
    characters: [
      createMockCharacter({
        id: CHAR_HOT_ID,
        name: '雾都守灯人·赛琳',
        tags: ['奇幻', '悬疑'],
        published_at: '2026-01-10T08:00:00Z',
        created_at: '2026-01-10T08:00:00Z',
      }),
      createMockCharacter({
        id: CHAR_NEW_ID,
        name: '白银港潮汐占星师',
        tagline: '在旧钟塔顶端解读潮汐预言的少女。',
        tags: ['治愈', '海洋'],
        metrics: {
          average_rating: 4.9,
          chat_count: 900,
          comment_count: 18,
          favorite_count: 120,
          hot_score: 420,
          like_count: 320,
          message_count: 4000,
          rating_count: 30,
          rating_sum: 147,
          tip_total_coins: 1200,
          view_count: 3400,
        },
        published_at: '2026-02-20T08:00:00Z',
        created_at: '2026-02-20T08:00:00Z',
      }),
    ],
    ...overrides,
  }
}

function PlazaEcho() {
  const location = useLocation()
  return <div>角色广场 {decodeURIComponent(location.search)}</div>
}

function renderCreatorPage(path = `/creators/${CREATOR_ID}`) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/creators/:creatorId" element={<CreatorProfilePage />} />
          <Route path="/leaderboards" element={<div>社区排行榜页</div>} />
          <Route path="/studio" element={<div>创作工坊页</div>} />
          <Route path="/chat/:sessionId" element={<div>对话工作台页</div>} />
          <Route path="/" element={<PlazaEcho />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('CreatorProfilePage', () => {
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
    vi.mocked(communityApi.fetchCreatorPublicProfile).mockResolvedValue(createMockProfile())
  })

  afterEach(() => {
    cleanup()
  })

  it('渲染创作者档案、真实粉丝数、核心数据指标与公开作品海报墙', async () => {
    renderCreatorPage()

    expect(await screen.findByRole('heading', { name: '墨迹工坊' })).toBeTruthy()
    expect(screen.getByText('C6')).toBeTruthy()
    expect(screen.getByText('Lv.9')).toBeTruthy()
    expect(screen.getByText('专注蒸汽朋克与东方诡谈长篇叙事角色卡创作。')).toBeTruthy()
    expect(screen.getByText(/加入于 2025-11-18/)).toBeTruthy()

    const statsRegion = screen.getByLabelText('创作者核心统计')
    expect(within(statsRegion).getByText('真实粉丝')).toBeTruthy()
    expect(within(statsRegion).getByText('328')).toBeTruthy()
    expect(within(statsRegion).getByText('公开作品')).toBeTruthy()
    expect(within(statsRegion).getByText('2')).toBeTruthy()
    expect(within(statsRegion).getByText('累计对话')).toBeTruthy()
    expect(within(statsRegion).getByText('2.4k')).toBeTruthy()
    expect(within(statsRegion).getByText('累计消息轮次')).toBeTruthy()
    expect(within(statsRegion).getByText('1.85万')).toBeTruthy()
    expect(within(statsRegion).getByText('累计获赏')).toBeTruthy()
    expect(within(statsRegion).getByText('3.6k')).toBeTruthy()

    const worksSection = screen.getByLabelText('创作者公开作品')
    const headingsBefore = within(worksSection).getAllByRole('heading', { level: 3 })
    expect(headingsBefore.map((node) => node.textContent)).toEqual(['雾都守灯人·赛琳', '白银港潮汐占星师'])

    fireEvent.click(screen.getByRole('button', { name: '最新' }))
    const headingsAfter = within(worksSection).getAllByRole('heading', { level: 3 })
    expect(headingsAfter.map((node) => node.textContent)).toEqual(['白银港潮汐占星师', '雾都守灯人·赛琳'])
  })

  it('未登录点击关注唤起登录弹窗且不调用关注接口', async () => {
    renderCreatorPage()

    fireEvent.click(await screen.findByRole('button', { name: '关注' }))

    expect(characterApi.toggleFollowCreator).not.toHaveBeenCalled()
    expect(useAuthStore.getState().authModalOpen).toBe(true)
    expect(useAuthStore.getState().authModalMode).toBe('login')
  })

  it('已登录点击关注调用 toggleFollowCreator 并实时更新真实粉丝数与按钮态', async () => {
    useAuthStore.setState({
      accessToken: 'mock-token',
      refreshToken: 'mock-refresh',
      user: createMockUser(VIEWER_ID),
      hydrated: true,
    })
    vi.mocked(characterApi.toggleFollowCreator).mockResolvedValue({
      creator_id: CREATOR_ID,
      is_following: true,
      follower_count: 329,
    })

    renderCreatorPage()

    fireEvent.click(await screen.findByRole('button', { name: '关注' }))

    await waitFor(() => {
      expect(characterApi.toggleFollowCreator).toHaveBeenCalledWith(CREATOR_ID)
    })
    expect(await screen.findByRole('button', { name: '已关注' })).toBeTruthy()
    const statsRegion = screen.getByLabelText('创作者核心统计')
    expect(within(statsRegion).getByText('329')).toBeTruthy()
  })

  it('本人主页隐藏关注按钮并展示进入创作工坊 CTA', async () => {
    useAuthStore.setState({
      accessToken: 'mock-token',
      refreshToken: 'mock-refresh',
      user: createMockUser(CREATOR_ID),
      hydrated: true,
    })

    renderCreatorPage()

    expect(await screen.findByRole('heading', { name: '墨迹工坊' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: '关注' })).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: '进入创作工坊' }))
    expect(await screen.findByText('创作工坊页')).toBeTruthy()
  })

  it('点击作品标签跳转至角色广场筛选视图', async () => {
    renderCreatorPage()
    fireEvent.click(await screen.findByRole('button', { name: '#奇幻' }))
    expect(await screen.findByText('角色广场 ?tag=奇幻')).toBeTruthy()
  })

  it('支持一键悬停开聊、空作品态与 404 错误提示', async () => {
    useAuthStore.setState({
      accessToken: 'mock-token',
      refreshToken: 'mock-refresh',
      user: createMockUser(VIEWER_ID),
      hydrated: true,
    })
    vi.mocked(chatSessionApi.createChatSession).mockResolvedValue({
      id: 'sess-77',
      character_id: CHAR_HOT_ID,
      title: '雾都守灯人·赛琳',
      created_at: '2026-01-12T00:00:00Z',
      updated_at: '2026-01-12T00:00:00Z',
    })

    renderCreatorPage()
    const quickChatButtons = await screen.findAllByRole('button', { name: '立即对话' })
    fireEvent.click(quickChatButtons[0])

    await waitFor(() => {
      expect(chatSessionApi.createChatSession).toHaveBeenCalledWith({ character_id: CHAR_HOT_ID })
    })
    expect(await screen.findByText('对话工作台页')).toBeTruthy()

    cleanup()
    vi.mocked(communityApi.fetchCreatorPublicProfile).mockResolvedValueOnce(
      createMockProfile({ character_count: 0, characters: [] }),
    )
    renderCreatorPage()
    expect(await screen.findByText('暂无公开角色作品')).toBeTruthy()

    cleanup()
    vi.mocked(communityApi.fetchCreatorPublicProfile).mockRejectedValueOnce(
      new ApiBusinessError(404, '目标创作者不存在', null, 404),
    )
    renderCreatorPage()
    expect(await screen.findByText('创作者不存在或已注销')).toBeTruthy()
  })
})
