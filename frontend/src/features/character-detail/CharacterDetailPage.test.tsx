import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { toast } from 'sonner'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// 补齐 happy-dom 中 Node.prototype.nodeName 与真实浏览器 DOM 规范的差异，使 DOMPurify 原生净化链路在单测中正常运行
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

import { CharacterDetailPage } from '@/features/character-detail/CharacterDetailPage'
import * as characterApi from '@/services/characterApi'
import * as chatSessionApi from '@/services/chatSessionApi'
import { useAuthStore } from '@/stores/authStore'
import type { ApiSchema } from '@/types/api'

vi.mock('@/services/characterApi', () => ({
  fetchCharacterDetail: vi.fn(),
  fetchCharacterComments: vi.fn(),
  fetchCharacterTipLeaderboard: vi.fn(),
  toggleCharacterLike: vi.fn(),
  toggleCharacterFavorite: vi.fn(),
  rateCharacter: vi.fn(),
  toggleFollowCreator: vi.fn(),
  createCharacterComment: vi.fn(),
  deleteCharacterComment: vi.fn(),
  tipCharacterCreator: vi.fn(),
  exportCharacterCardFile: vi.fn(),
}))

vi.mock('@/services/chatSessionApi', () => ({ createChatSession: vi.fn() }))
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }))

const CHARACTER_ID = '11111111-1111-4111-8111-111111111111'
const CREATOR_ID = '22222222-2222-4222-8222-222222222222'
const CURRENT_USER_ID = '33333333-3333-4333-8333-333333333333'
const COMMENT_ID = '44444444-4444-4444-8444-444444444444'
const SUPPORTER_ID = '66666666-6666-4666-8666-666666666666'

function createMockUser(): ApiSchema<'UserProfileData'> {
  return {
    user_id: CURRENT_USER_ID,
    username: '旅人甲',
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

function createMockDetail(overrides?: Partial<ApiSchema<'CharacterDetailData'>>): ApiSchema<'CharacterDetailData'> {
  return {
    id: CHARACTER_ID,
    creator_id: CREATOR_ID,
    name: '雾都守灯人·赛琳',
    tagline: '在永夜的煤气灯下，替迷途者收拢遗失的记忆。',
    category: '奇幻悬疑',
    status: 'published',
    spec_version: 'v3',
    character_version: '1.2.0',
    is_nsfw: false,
    is_liked: false,
    is_favorited: false,
    is_following_creator: false,
    rating: null,
    avatar_url: '',
    banner_url: '',
    prologue_html:
      '<section><h2>深渊回响</h2><p onclick="window.__xss = 1">浓雾漫过钟楼台阶。</p><img src="x" onerror="window.__injected = true" /></section>',
    first_message: '“夜安，旅人。你的提灯已经熄灭很久了。”',
    alternate_greetings: ['“雨声太大了，先到钟楼门廊下避一避吧。”'],
    description: '赛琳是雾都旧城区的最后一位守灯人，随身携带一枚能照见记忆残影的琥珀油灯。',
    personality: '克制、温柔、洞察人心，但对过往缄口不言。',
    scenario: '工业蒸汽与神秘学交织的雨夜孤城。',
    creator_notes: '建议配合长上下文预设游玩。',
    tags: ['奇幻', '悬疑', '治愈'],
    setting_char_count: 4200,
    world_book_entry_count: 14,
    created_at: '2026-01-02T00:00:00Z',
    updated_at: '2026-01-03T00:00:00Z',
    creator: { user_id: CREATOR_ID, username: '墨迹工坊', avatar_url: '', creator_level: 4, follower_count: 328 },
    metrics: {
      average_rating: 4.6,
      chat_count: 84,
      comment_count: 1,
      favorite_count: 25,
      hot_score: 99,
      like_count: 12,
      message_count: 420,
      rating_count: 10,
      rating_sum: 46,
      tip_total_coins: 650,
      view_count: 910,
    },
    ...overrides,
  }
}

function createMockComment(overrides?: Partial<ApiSchema<'CharacterCommentData'>>): ApiSchema<'CharacterCommentData'> {
  return {
    id: COMMENT_ID,
    character_id: CHARACTER_ID,
    user_id: CURRENT_USER_ID,
    username: '旅人甲',
    avatar_url: '',
    content: '氛围塑造太棒了，首句就很有代入感！',
    parent_id: null,
    player_level: 5,
    creator_level: 3,
    tipped_total: 260,
    created_at: '2026-01-03T12:00:00Z',
    updated_at: '2026-01-03T12:00:00Z',
    ...overrides,
  }
}

function createMockLeaderboard(
  overrides?: Partial<ApiSchema<'CharacterTipLeaderboardData'>>,
): ApiSchema<'CharacterTipLeaderboardData'> {
  return {
    character_id: CHARACTER_ID,
    total_coins: 650,
    total_tip_count: 3,
    unique_supporters: 2,
    items: [
      {
        user_id: SUPPORTER_ID,
        username: '金灯守望者',
        avatar_url: '',
        player_level: 7,
        total_amount: 500,
        tip_count: 2,
        last_tipped_at: '2026-01-03T10:00:00Z',
      },
      {
        user_id: CURRENT_USER_ID,
        username: '旅人甲',
        avatar_url: '',
        player_level: 3,
        total_amount: 150,
        tip_count: 1,
        last_tipped_at: '2026-01-03T09:00:00Z',
      },
    ],
    ...overrides,
  }
}

function PlazaEcho() {
  const location = useLocation()
  return <div>角色广场 {decodeURIComponent(location.search)}</div>
}

function renderDetailPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[`/characters/${CHARACTER_ID}`]}>
        <Routes>
          <Route path="/characters/:characterId" element={<CharacterDetailPage />} />
          <Route path="/chat/:sessionId" element={<div>已进入对话工作台</div>} />
          <Route path="/" element={<PlazaEcho />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('CharacterDetailPage', () => {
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

    useAuthStore.setState({
      accessToken: null,
      refreshToken: null,
      user: null,
      hydrated: true,
      authModalOpen: false,
      authModalMode: 'login',
    })

    vi.mocked(characterApi.fetchCharacterDetail).mockResolvedValue(createMockDetail())
    vi.mocked(characterApi.fetchCharacterComments).mockResolvedValue({
      items: [createMockComment()],
      total: 1,
      page: 1,
      page_size: 10,
      has_more: false,
    })
    vi.mocked(characterApi.fetchCharacterTipLeaderboard).mockResolvedValue(createMockLeaderboard())
  })

  afterEach(() => {
    cleanup()
  })

  it('渲染角色详情、设定体量统计条、真实打赏榜并经 SafeHtml 过滤序言中的危险属性与标签', async () => {
    const { container } = renderDetailPage()

    expect(await screen.findByRole('heading', { name: '雾都守灯人·赛琳' })).toBeTruthy()
    expect(screen.getByText('328 位粉丝')).toBeTruthy()
    expect(screen.getByText('4.2k 字')).toBeTruthy()
    expect(screen.getByText('14 条')).toBeTruthy()
    expect(screen.getByText('420 轮')).toBeTruthy()
    expect(screen.getByText('650 币')).toBeTruthy()
    expect(screen.getByText('深渊回响')).toBeTruthy()
    expect(screen.getByText('浓雾漫过钟楼台阶。')).toBeTruthy()
    expect(container.querySelector('script')).toBeNull()
    expect(container.querySelector('[onclick]')).toBeNull()
    expect(container.querySelector('img[onerror]')).toBeNull()

    expect(await screen.findByText('累计 650 币 · 3 笔 · 2 位支持者')).toBeTruthy()
    expect(screen.getByText('金灯守望者')).toBeTruthy()
    expect(screen.getByText('Lv.7')).toBeTruthy()
    expect(screen.getByText('500 币')).toBeTruthy()
  })

  it('交互式 prologue_html 渲染于无 allow-same-origin 的严格 CSP SandboxFrame 并展示安全沙箱徽标', async () => {
    vi.mocked(characterApi.fetchCharacterDetail).mockResolvedValue(
      createMockDetail({
        prologue_html:
          '<div data-interactive="true"><style>.glow{color:#f59e0b}</style><p class="glow">交互序幕</p><script>window.__sandboxRun = 1</script></div>',
      }),
    )

    const { container } = renderDetailPage()

    expect(await screen.findByText('安全沙箱交互序幕')).toBeTruthy()
    const iframe = container.querySelector('iframe')
    expect(iframe).not.toBeNull()
    expect(iframe?.getAttribute('sandbox')).toBe('allow-scripts')
    expect(iframe?.getAttribute('sandbox')).not.toContain('allow-same-origin')
    expect(iframe?.getAttribute('srcdoc')).toContain("default-src 'none'")
    expect(iframe?.getAttribute('srcdoc')).toContain('交互序幕')
    expect(container.querySelector('script')).toBeNull()
  })

  it('打赏榜为空时展示优雅空态提示，并支持 18+ 分级标记、标签联动广场与复制分享链接', async () => {
    const writeTextMock = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: writeTextMock } })

    vi.mocked(characterApi.fetchCharacterDetail).mockResolvedValue(createMockDetail({ is_nsfw: true }))
    vi.mocked(characterApi.fetchCharacterTipLeaderboard).mockResolvedValue(
      createMockLeaderboard({ total_coins: 0, total_tip_count: 0, unique_supporters: 0, items: [] }),
    )

    renderDetailPage()

    expect(await screen.findByText('18+ 分级')).toBeTruthy()
    expect(await screen.findByText('成为第一位打赏支持的玩家')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: '复制分享链接' }))
    await waitFor(() => {
      expect(writeTextMock).toHaveBeenCalledWith(`${window.location.origin}/characters/${CHARACTER_ID}`)
      expect(toast.success).toHaveBeenCalledWith('分享链接已复制到剪贴板')
    })

    fireEvent.click(screen.getByRole('button', { name: '#奇幻' }))
    expect(await screen.findByText('角色广场 ?tag=奇幻')).toBeTruthy()
  })

  it('评论区支持切换最早排序并展示玩家等级、创作者等级与已打赏高亮徽标', async () => {
    renderDetailPage()

    expect(await screen.findByText('Lv.5')).toBeTruthy()
    expect(screen.getByText('C3')).toBeTruthy()
    expect(screen.getByText('已打赏 260 币')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: '最早' }))
    await waitFor(() => {
      expect(characterApi.fetchCharacterComments).toHaveBeenCalledWith(
        CHARACTER_ID,
        { sort: 'oldest', page: 1, page_size: 10 },
        expect.any(AbortSignal),
      )
    })
  })

  it('未登录点击点赞时唤起登录弹窗而不发起点赞请求', async () => {
    renderDetailPage()
    fireEvent.click(await screen.findByRole('button', { name: /点赞/ }))

    expect(characterApi.toggleCharacterLike).not.toHaveBeenCalled()
    expect(useAuthStore.getState().authModalOpen).toBe(true)
    expect(useAuthStore.getState().authModalMode).toBe('login')
  })

  it('已登录完成点赞、评分、开场白开聊、发表评论及经 ConfirmDialog 二次确认删除评论', async () => {
    useAuthStore.setState({
      accessToken: 'mock-token',
      refreshToken: 'mock-refresh',
      user: createMockUser(),
      hydrated: true,
    })

    vi.mocked(characterApi.toggleCharacterLike).mockResolvedValue({
      character_id: CHARACTER_ID,
      is_liked: true,
      like_count: 13,
      hot_score: 105,
    })
    vi.mocked(characterApi.rateCharacter).mockResolvedValue({
      character_id: CHARACTER_ID,
      rating: 5,
      average_rating: 4.7,
      rating_count: 11,
      rating_sum: 51,
      hot_score: 108,
    })
    vi.mocked(characterApi.createCharacterComment).mockResolvedValue(
      createMockComment({ id: '55555555-5555-4555-8555-555555555555', content: '非常细腻的设定！' }),
    )
    vi.mocked(characterApi.deleteCharacterComment).mockResolvedValue({
      comment_id: COMMENT_ID,
      comment_count: 0,
      deleted: true,
    })
    vi.mocked(chatSessionApi.createChatSession).mockResolvedValue({
      id: 'sess-99',
      character_id: CHARACTER_ID,
      title: '雾都守灯人·赛琳',
      created_at: '2026-01-03T12:00:00Z',
      updated_at: '2026-01-03T12:00:00Z',
    })

    renderDetailPage()

    fireEvent.click(await screen.findByRole('button', { name: /点赞/ }))
    await waitFor(() => expect(characterApi.toggleCharacterLike).toHaveBeenCalledWith(CHARACTER_ID))

    fireEvent.click(screen.getByRole('button', { name: '评 5 星' }))
    await waitFor(() => expect(characterApi.rateCharacter).toHaveBeenCalledWith(CHARACTER_ID, { rating: 5 }))

    fireEvent.change(screen.getByLabelText('评论输入框'), { target: { value: '非常细腻的设定！' } })
    fireEvent.click(screen.getByRole('button', { name: '发表评论' }))
    await waitFor(() => {
      expect(characterApi.createCharacterComment).toHaveBeenCalledWith(CHARACTER_ID, {
        content: '非常细腻的设定！',
        parent_id: null,
      })
    })

    fireEvent.click(await screen.findByRole('button', { name: '删除评论' }))
    expect(characterApi.deleteCharacterComment).not.toHaveBeenCalled()
    fireEvent.click(await screen.findByRole('button', { name: '确认删除' }))
    await waitFor(() => expect(characterApi.deleteCharacterComment).toHaveBeenCalledWith(CHARACTER_ID, COMMENT_ID))

    fireEvent.click(screen.getByRole('button', { name: '备用开场白 #1' }))
    fireEvent.click(screen.getByRole('button', { name: '从此开场白开始对话' }))
    await waitFor(() => {
      expect(chatSessionApi.createChatSession).toHaveBeenCalledWith({ character_id: CHARACTER_ID, greeting_index: 1 })
    })
    expect(await screen.findByText('已进入对话工作台')).toBeTruthy()
  })

  it('已登录可通过打赏弹窗提交幂等打赏请求并联动刷新打赏榜与评论区', async () => {
    useAuthStore.setState({
      accessToken: 'mock-token',
      refreshToken: 'mock-refresh',
      user: createMockUser(),
      hydrated: true,
    })

    vi.mocked(characterApi.tipCharacterCreator).mockResolvedValue({
      character_id: CHARACTER_ID,
      tip_total_coins: 750,
      tip: {
        currency: 'star',
        gross_amount: 100,
        creator_net_amount: 90,
        platform_fee: 10,
        sender_balance_after: 1100,
        sender_tx_id: 'tx-sender-1',
        recipient_tx_id: 'tx-recipient-1',
        recipient_user_id: CREATOR_ID,
      },
    })

    renderDetailPage()
    await screen.findByText('金灯守望者')
    const tipsCallsBefore = vi.mocked(characterApi.fetchCharacterTipLeaderboard).mock.calls.length
    const commentsCallsBefore = vi.mocked(characterApi.fetchCharacterComments).mock.calls.length

    fireEvent.click(await screen.findByRole('button', { name: '打赏支持' }))
    fireEvent.click(await screen.findByRole('button', { name: '100' }))
    fireEvent.change(screen.getByLabelText(/附言鼓励/), { target: { value: '期待续作' } })
    fireEvent.click(screen.getByRole('button', { name: /确认打赏/ }))

    await waitFor(() => {
      expect(characterApi.tipCharacterCreator).toHaveBeenCalledWith(
        CHARACTER_ID,
        { amount: 100, currency: 'star', note: '期待续作' },
        expect.stringMatching(/^tip-/),
      )
    })
    await waitFor(() => {
      expect(vi.mocked(characterApi.fetchCharacterTipLeaderboard).mock.calls.length).toBeGreaterThan(tipsCallsBefore)
      expect(vi.mocked(characterApi.fetchCharacterComments).mock.calls.length).toBeGreaterThan(commentsCallsBefore)
    })
  })
})
