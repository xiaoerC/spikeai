import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { LeaderboardsPage } from '@/features/leaderboards/LeaderboardsPage'
import { TagsDirectoryPage } from '@/features/tags/TagsDirectoryPage'
import { fetchCommunityLeaderboards, fetchCommunityTagsDirectory } from '@/services/communityApi'
import type { ApiSchema } from '@/types/api'

vi.mock('@/services/communityApi', () => ({
  fetchCommunityLeaderboards: vi.fn(),
  fetchCommunityTagsDirectory: vi.fn(),
}))

const mockedFetchLeaderboards = vi.mocked(fetchCommunityLeaderboards)
const mockedFetchTagsDirectory = vi.mocked(fetchCommunityTagsDirectory)

function buildCharacter(overrides: Partial<ApiSchema<'CharacterListItem'>> = {}): ApiSchema<'CharacterListItem'> {
  return {
    id: '11111111-1111-4111-8111-111111111111',
    creator_id: '22222222-2222-4222-8222-222222222222',
    creator_name: '林雾',
    creator_avatar_url: '',
    name: '赛博歌姬·洛汐',
    tagline: '在霓虹雨夜守护失落旋律的机械人偶',
    category: 'sci-fi',
    avatar_url: '',
    tags: ['赛博朋克', '世界书'],
    spec_version: 'v3',
    is_nsfw: false,
    status: 'published',
    metrics: {
      average_rating: 4.9,
      chat_count: 2340,
      hot_score: 12800,
      like_count: 520,
      favorite_count: 310,
      comment_count: 42,
      message_count: 18500,
      rating_count: 88,
      rating_sum: 431,
      tip_total_coins: 960,
      view_count: 14200,
    },
    published_at: '2026-01-01T00:00:00Z',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    ...overrides,
  }
}

function buildLeaderboardsData(
  overrides: Partial<ApiSchema<'CommunityLeaderboardsData'>> = {},
): ApiSchema<'CommunityLeaderboardsData'> {
  return {
    period: 'all',
    generated_at: '2026-06-01T12:00:00Z',
    hot_characters: [
      buildCharacter(),
      buildCharacter({
        id: '11111111-1111-4111-8111-111111111112',
        creator_id: '22222222-2222-4222-8222-222222222223',
        creator_name: '苏砚',
        name: '长安诡事录·谢昭',
        category: 'ancient',
        metrics: {
          average_rating: 4.7,
          chat_count: 1120,
          hot_score: 8400,
          like_count: 300,
          favorite_count: 190,
          comment_count: 28,
          message_count: 9200,
          rating_count: 50,
          rating_sum: 235,
          tip_total_coins: 320,
          view_count: 8100,
        },
      }),
    ],
    chat_characters: [
      buildCharacter({
        id: '11111111-1111-4111-8111-111111111113',
        creator_id: '22222222-2222-4222-8222-222222222224',
        creator_name: '白鸦',
        name: '星轨酒馆·艾琳',
        category: 'fantasy',
        metrics: {
          average_rating: 4.8,
          chat_count: 4680,
          hot_score: 7900,
          like_count: 410,
          favorite_count: 260,
          comment_count: 33,
          message_count: 35600,
          rating_count: 64,
          rating_sum: 307,
          tip_total_coins: 640,
          view_count: 10500,
        },
      }),
    ],
    top_creators: [
      {
        user_id: '33333333-3333-4333-8333-333333333331',
        username: '夜航织梦师',
        avatar_url: '',
        bio: '专注赛博朋克与悬疑群像世界书构建',
        creator_level: 5,
        character_count: 18,
        follower_count: 1450,
        hot_score_sum: 42000,
        total_chats: 12600,
        total_tips: 3800,
      },
      {
        user_id: '33333333-3333-4333-8333-333333333332',
        username: '青瓷月影',
        avatar_url: '',
        bio: '古风权谋与宿命长线剧情作者',
        creator_level: 3,
        character_count: 9,
        follower_count: 680,
        hot_score_sum: 21500,
        total_chats: 5400,
        total_tips: 1200,
      },
    ],
    ...overrides,
  }
}

function buildTagsDirectoryData(
  overrides: Partial<ApiSchema<'CommunityTagsDirectoryData'>> = {},
): ApiSchema<'CommunityTagsDirectoryData'> {
  return {
    total_published_characters: 128,
    categories: [
      {
        category: 'fantasy',
        character_count: 46,
        total_chats: 18200,
        sample_character_name: '星轨酒馆·艾琳',
        sample_cover_url: 'https://cdn.naro.test/covers/fantasy.jpg',
      },
      {
        category: 'sci-fi',
        character_count: 34,
        total_chats: 12400,
        sample_character_name: '赛博歌姬·洛汐',
        sample_cover_url: '',
      },
    ],
    tags: [
      { tag: '赛博朋克', character_count: 29, sample_cover_url: '' },
      { tag: '世界书', character_count: 54, sample_cover_url: '' },
      { tag: '甜宠治愈', character_count: 17, sample_cover_url: '' },
    ],
    ...overrides,
  }
}

function renderWithProviders(element: React.ReactElement, initialPath: string) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialPath]}>
        <Routes>
          <Route path="/leaderboards" element={element} />
          <Route path="/tags" element={element} />
          <Route path="/" element={<div>角色广场页</div>} />
          <Route path="/characters/:characterId" element={<div>角色详情页</div>} />
          <Route path="/creators/:creatorId" element={<div>创作者主页</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('LeaderboardsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  afterEach(() => {
    cleanup()
  })

  it('refetches on week period toggle and renders creator leaderboard with /creators/:id links', async () => {
    mockedFetchLeaderboards.mockResolvedValueOnce(buildLeaderboardsData()).mockResolvedValueOnce(
      buildLeaderboardsData({
        period: 'week',
        hot_characters: [
          buildCharacter({
            id: '11111111-1111-4111-8111-111111111199',
            name: '周榜黑马·雾都侦探',
          }),
        ],
      }),
    )

    renderWithProviders(<LeaderboardsPage />, '/leaderboards')

    expect(screen.getByRole('heading', { name: /叙梦 Naro · 社区风云榜/ })).toBeTruthy()
    expect(await screen.findByText('赛博歌姬·洛汐')).toBeTruthy()
    expect(screen.getByText('TOP 1')).toBeTruthy()
    expect(screen.getByText('TOP 2')).toBeTruthy()

    const characterLink = screen.getByRole('link', { name: /查看角色 赛博歌姬·洛汐/ })
    expect(characterLink.getAttribute('href')).toBe('/characters/11111111-1111-4111-8111-111111111111')
    const creatorEntryLink = screen.getByRole('link', { name: '查看创作者 林雾 的主页' })
    expect(creatorEntryLink.getAttribute('href')).toBe('/creators/22222222-2222-4222-8222-222222222222')

    // 切换时间维度至周榜并验证重新发起周榜请求
    fireEvent.click(screen.getByRole('button', { name: '周榜' }))
    await waitFor(() => {
      expect(mockedFetchLeaderboards).toHaveBeenLastCalledWith({ period: 'week', limit: 20 }, expect.anything())
    })
    expect(await screen.findByText('周榜黑马·雾都侦探')).toBeTruthy()

    // 切换至角色畅聊榜并校验畅聊数据
    fireEvent.click(screen.getByRole('tab', { name: /角色畅聊榜/ }))
    expect(await screen.findByText('星轨酒馆·艾琳')).toBeTruthy()
    expect(screen.getByText('3.56万 轮')).toBeTruthy()

    // 切换至创作者影响力榜并验证创作者字段与主页链接
    fireEvent.click(screen.getByRole('tab', { name: /创作者影响力榜/ }))
    expect(await screen.findByText('夜航织梦师')).toBeTruthy()
    expect(screen.getByText('C5')).toBeTruthy()
    expect(screen.getByText('专注赛博朋克与悬疑群像世界书构建')).toBeTruthy()
    expect(screen.getByText('1.4k')).toBeTruthy()
    expect(screen.getByText('1.26万')).toBeTruthy()
    expect(screen.getByText('3.8k 星元')).toBeTruthy()

    const creatorProfileLink = screen.getByRole('link', { name: '查看创作者 夜航织梦师 的公开主页' })
    expect(creatorProfileLink.getAttribute('href')).toBe('/creators/33333333-3333-4333-8333-333333333331')
  })

  it('renders error retry and empty state cleanly', async () => {
    mockedFetchLeaderboards.mockRejectedValueOnce(new Error('榜单聚合接口暂时超时')).mockResolvedValueOnce(
      buildLeaderboardsData({
        hot_characters: [],
        chat_characters: [],
        top_creators: [],
      }),
    )

    renderWithProviders(<LeaderboardsPage />, '/leaderboards')

    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.getByText('榜单聚合接口暂时超时')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: '重试' }))
    expect(await screen.findByText('当前时间维度暂无上榜角色')).toBeTruthy()
  })
})

describe('TagsDirectoryPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  afterEach(() => {
    cleanup()
  })

  it('renders localized category cards, filters tags in real time, and links to market filters', async () => {
    mockedFetchTagsDirectory.mockResolvedValueOnce(buildTagsDirectoryData())

    renderWithProviders(<TagsDirectoryPage />, '/tags')

    expect(await screen.findByText('128 张')).toBeTruthy()
    expect(screen.getByText('奇幻')).toBeTruthy()
    expect(screen.getByText('46 张')).toBeTruthy()
    expect(screen.getByText('科幻')).toBeTruthy()
    expect(screen.getByText('34 张')).toBeTruthy()
    expect(screen.getByText('代表 · 星轨酒馆·艾琳')).toBeTruthy()

    const fantasyLink = screen.getByRole('link', { name: /浏览 奇幻 题材专题/ })
    expect(fantasyLink.getAttribute('href')).toBe('/?category=fantasy')

    const cyberTagLink = screen.getByRole('link', { name: /#赛博朋克/ })
    expect(cyberTagLink.getAttribute('href')).toBe(`/?tag=${encodeURIComponent('赛博朋克')}`)

    // 实时过滤标签与题材
    const filterInput = screen.getByRole('searchbox', { name: '过滤题材与标签' })
    fireEvent.change(filterInput, { target: { value: '甜宠' } })

    expect(screen.getByRole('link', { name: /#甜宠治愈/ }).getAttribute('href')).toBe(
      `/?tag=${encodeURIComponent('甜宠治愈')}`,
    )
    expect(screen.queryByRole('link', { name: /#赛博朋克/ })).toBeNull()
    expect(screen.queryByRole('link', { name: /浏览 奇幻 题材专题/ })).toBeNull()

    // 清空关键词后全部恢复
    fireEvent.click(screen.getByRole('button', { name: '清空过滤关键词' }))
    expect(screen.getByRole('link', { name: /#赛博朋克/ })).toBeTruthy()
    expect(screen.getByRole('link', { name: /浏览 奇幻 题材专题/ })).toBeTruthy()
  })

  it('shows empty filter feedback and supports error retry', async () => {
    mockedFetchTagsDirectory
      .mockRejectedValueOnce(new Error('题材目录服务异常'))
      .mockResolvedValueOnce(buildTagsDirectoryData())

    renderWithProviders(<TagsDirectoryPage />, '/tags')

    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.getByText('题材目录服务异常')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: '重试' }))
    expect(await screen.findByText('奇幻')).toBeTruthy()

    fireEvent.change(screen.getByRole('searchbox', { name: '过滤题材与标签' }), {
      target: { value: '不存在的冷门标签' },
    })
    expect(screen.getByText('未找到匹配的题材或标签')).toBeTruthy()
  })
})
