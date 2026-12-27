import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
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
  toggleCharacterLike: vi.fn(),
  toggleCharacterFavorite: vi.fn(),
  rateCharacter: vi.fn(),
  toggleFollowCreator: vi.fn(),
  createCharacterComment: vi.fn(),
  deleteCharacterComment: vi.fn(),
  tipCharacterCreator: vi.fn(),
  exportCharacterCardFile: vi.fn(),
}))

vi.mock('@/services/chatSessionApi', () => ({
  createChatSession: vi.fn(),
}))

vi.mock('sonner', () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    info: vi.fn(),
  },
}))

const CHARACTER_ID = '11111111-1111-4111-8111-111111111111'
const CREATOR_ID = '22222222-2222-4222-8222-222222222222'
const CURRENT_USER_ID = '33333333-3333-4333-8333-333333333333'
const COMMENT_ID = '44444444-4444-4444-8444-444444444444'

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
      '<section><h2>深渊回响</h2><p onclick="window.__xss = 1">浓雾漫过钟楼台阶。</p><script>window.__injected = true</script></section>',
    first_message: '“夜安，旅人。你的提灯已经熄灭很久了。”',
    alternate_greetings: ['“雨声太大了，先到钟楼门廊下避一避吧。”'],
    description: '赛琳是雾都旧城区的最后一位守灯人，随身携带一枚能照见记忆残影的琥珀油灯。',
    personality: '克制、温柔、洞察人心，但对过往缄口不言。',
    scenario: '工业蒸汽与神秘学交织的雨夜孤城。',
    creator_notes: '建议配合长上下文预设游玩。',
    tags: ['奇幻', '悬疑', '治愈'],
    world_book_entry_count: 14,
    created_at: '2026-01-02T00:00:00Z',
    updated_at: '2026-01-03T00:00:00Z',
    creator: {
      user_id: CREATOR_ID,
      username: '墨迹工坊',
      avatar_url: '',
      creator_level: 4,
      follower_count: 328,
    },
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
      tip_total_coins: 500,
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
    created_at: '2026-01-03T12:00:00Z',
    updated_at: '2026-01-03T12:00:00Z',
    ...overrides,
  }
}

function renderDetailPage() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[`/characters/${CHARACTER_ID}`]}>
        <Routes>
          <Route path="/characters/:characterId" element={<CharacterDetailPage />} />
          <Route path="/chat/:sessionId" element={<div>已进入对话工作台</div>} />
          <Route path="/" element={<div>角色广场</div>} />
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
  })

  afterEach(() => {
    cleanup()
  })

  it('渲染角色详情、真实粉丝数并经 SafeHtml 过滤序言中的 script 与危险事件', async () => {
    const { container } = renderDetailPage()

    expect(await screen.findByRole('heading', { name: '雾都守灯人·赛琳' })).toBeTruthy()
    expect(screen.getByText('328 位粉丝')).toBeTruthy()
    expect(screen.getByText('深渊回响')).toBeTruthy()
    expect(screen.getByText('浓雾漫过钟楼台阶。')).toBeTruthy()
    expect(container.querySelector('script')).toBeNull()
    expect(container.querySelector('[onclick]')).toBeNull()
  })

  it('未登录点击点赞时唤起登录弹窗而不发起点赞请求', async () => {
    renderDetailPage()

    const likeButton = await screen.findByRole('button', { name: /点赞/ })
    fireEvent.click(likeButton)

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
      createMockComment({
        id: '55555555-5555-4555-8555-555555555555',
        content: '非常细腻的设定！',
      }),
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

    const likeButton = await screen.findByRole('button', { name: /点赞/ })
    fireEvent.click(likeButton)
    await waitFor(() => {
      expect(characterApi.toggleCharacterLike).toHaveBeenCalledWith(CHARACTER_ID)
    })

    const fiveStarButton = screen.getByRole('button', { name: '评 5 星' })
    fireEvent.click(fiveStarButton)
    await waitFor(() => {
      expect(characterApi.rateCharacter).toHaveBeenCalledWith(CHARACTER_ID, { rating: 5 })
    })

    const commentInput = screen.getByLabelText('评论输入框')
    fireEvent.change(commentInput, { target: { value: '非常细腻的设定！' } })
    fireEvent.click(screen.getByRole('button', { name: '发表评论' }))
    await waitFor(() => {
      expect(characterApi.createCharacterComment).toHaveBeenCalledWith(CHARACTER_ID, {
        content: '非常细腻的设定！',
        parent_id: null,
      })
    })

    const deleteTrigger = await screen.findByRole('button', { name: '删除评论' })
    fireEvent.click(deleteTrigger)
    expect(characterApi.deleteCharacterComment).not.toHaveBeenCalled()

    const confirmDeleteBtn = await screen.findByRole('button', { name: '确认删除' })
    fireEvent.click(confirmDeleteBtn)
    await waitFor(() => {
      expect(characterApi.deleteCharacterComment).toHaveBeenCalledWith(CHARACTER_ID, COMMENT_ID)
    })

    fireEvent.click(screen.getByRole('button', { name: '备用开场白 #1' }))
    fireEvent.click(screen.getByRole('button', { name: '从此开场白开始对话' }))
    await waitFor(() => {
      expect(chatSessionApi.createChatSession).toHaveBeenCalledWith({
        character_id: CHARACTER_ID,
        greeting_index: 1,
      })
    })
    expect(await screen.findByText('已进入对话工作台')).toBeTruthy()
  })

  it('已登录可通过打赏弹窗提交幂等打赏请求', async () => {
    useAuthStore.setState({
      accessToken: 'mock-token',
      refreshToken: 'mock-refresh',
      user: createMockUser(),
      hydrated: true,
    })

    vi.mocked(characterApi.tipCharacterCreator).mockResolvedValue({
      character_id: CHARACTER_ID,
      tip_total_coins: 600,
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
  })
})
