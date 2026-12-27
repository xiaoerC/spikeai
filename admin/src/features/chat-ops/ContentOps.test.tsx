import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App as AntdApp, ConfigProvider } from 'antd'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { CUsersPage } from '@/features/c-users/CUsersPage'
import { CharactersReviewPage } from '@/features/characters/CharactersReviewPage'
import { ChatOpsPage } from '@/features/chat-ops/ChatOpsPage'
import * as adminOpsApi from '@/services/adminOpsApi'
import { useAdminAuthStore } from '@/stores/adminAuthStore'
import type { ApiSchema } from '@/types/api'

vi.mock('@/services/adminOpsApi', () => ({
  fetchAdminCUsers: vi.fn(),
  fetchAdminCUserDetail: vi.fn(),
  updateAdminCUserStatus: vi.fn(),
  fetchAdminCharacters: vi.fn(),
  fetchAdminCharacterDetail: vi.fn(),
  reviewAdminCharacter: vi.fn(),
  fetchAdminChatSessions: vi.fn(),
  fetchAdminChatTranscript: vi.fn(),
}))

const mockedApi = vi.mocked(adminOpsApi)

function renderWithProviders(ui: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <ConfigProvider>
        <AntdApp>
          <MemoryRouter>{ui}</MemoryRouter>
        </AntdApp>
      </ConfigProvider>
    </QueryClientProvider>,
  )
}

function seedAuthorizedAdmin() {
  useAdminAuthStore.getState().setMePayload({
    profile: {
      id: '99999999-9999-4999-8999-999999999999',
      username: 'content_reviewer',
      email: 'reviewer@spikeai.test',
      display_name: '内容治理专员',
      is_super_admin: false,
      status: 'active',
      created_at: '2026-12-01T00:00:00Z',
    },
    permissions: [
      'admin:user:read',
      'admin:user:write',
      'admin:character:read',
      'admin:character:review',
      'admin:chat:read',
    ],
    menus: [],
    roles: [],
  })
}

beforeAll(() => {
  if (!window.matchMedia) {
    Object.defineProperty(window, 'matchMedia', {
      writable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        matches: false,
        media: query,
        onchange: null,
        addListener: vi.fn(),
        removeListener: vi.fn(),
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        dispatchEvent: vi.fn(),
      })),
    })
  }
  if (!globalThis.ResizeObserver) {
    globalThis.ResizeObserver = class ResizeObserver {
      observe() {}
      unobserve() {}
      disconnect() {}
    }
  }
})

beforeEach(() => {
  vi.clearAllMocks()
  useAdminAuthStore.getState().clearSession()
  seedAuthorizedAdmin()
})

afterEach(() => {
  cleanup()
})

describe('ContentOps integration workflows', () => {
  it('supports C-user profile drawer and banning with required reason', async () => {
    const userId = '11111111-1111-4111-8111-111111111111'
    const userItem: ApiSchema<'AdminCUserItemOut'> = {
      id: userId,
      email: 'alice@example.com',
      username: '爱丽丝',
      status: 'active',
      star_coins: 12500,
      moon_gems: 340,
      vip_level: 2,
      player_level: 9,
      creator_level: 4,
      invite_code: 'NARO2026',
      token_version: 3,
      created_at: '2026-12-10T08:00:00Z',
      updated_at: '2026-12-20T08:00:00Z',
    }
    const userDetail: ApiSchema<'AdminCUserDetailOut'> = {
      ...userItem,
      bio: '热爱硬科幻叙事创作',
      badges: ['pioneer_creator', 'top_writer'],
      invited_by_id: null,
      player_xp: 4800,
      creator_xp: 1200,
      wallet_version: 11,
      character_count: 6,
      chat_session_count: 42,
    }
    const statusResult: ApiSchema<'AdminCUserStatusOut'> = {
      id: userId,
      email: 'alice@example.com',
      previous_status: 'active',
      status: 'disabled',
      token_version: 4,
      sessions_revoked: true,
      updated_at: '2026-12-26T10:00:00Z',
    }

    mockedApi.fetchAdminCUsers.mockResolvedValue({
      items: [userItem],
      total: 1,
      page: 1,
      page_size: 20,
    })
    mockedApi.fetchAdminCUserDetail.mockResolvedValue(userDetail)
    mockedApi.updateAdminCUserStatus.mockResolvedValue(statusResult)

    renderWithProviders(<CUsersPage />)

    expect(await screen.findByText('爱丽丝')).toBeTruthy()
    expect(screen.getByText('12,500')).toBeTruthy()
    expect(screen.getByText('v3')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: '查看档案' }))
    expect(await screen.findByText('热爱硬科幻叙事创作')).toBeTruthy()
    expect(screen.getByText('NARO2026')).toBeTruthy()
    expect(screen.getByText('pioneer_creator')).toBeTruthy()
    expect(mockedApi.fetchAdminCUserDetail).toHaveBeenCalledWith(userId, expect.anything())

    fireEvent.click(screen.getByRole('button', { name: 'Close' }))

    fireEvent.click(screen.getByRole('button', { name: '封禁' }))
    const dialog = await screen.findByRole('dialog', { name: '确认封禁 C 端用户账号' })
    expect(within(dialog).getByText(/递增该用户的 token_version/)).toBeTruthy()

    const reasonInput = within(dialog).getByRole('textbox')
    fireEvent.change(reasonInput, { target: { value: '命中违规导流风控规则，执行全端封禁' } })
    fireEvent.click(within(dialog).getByRole('button', { name: '确认封禁并踢下线' }))

    await waitFor(() => {
      expect(mockedApi.updateAdminCUserStatus).toHaveBeenCalledWith(userId, {
        status: 'disabled',
        reason: '命中违规导流风控规则，执行全端封禁',
      })
    })
  })

  it('renders character card prologue_html safely as escaped plain text and submits review action', async () => {
    const characterId = '22222222-2222-4222-8222-222222222222'
    const xssPayload = '<script>alert(1)</script><img src="x" onerror="window.__xss=1" />'

    const characterItem: ApiSchema<'AdminCharacterItemOut'> = {
      id: characterId,
      name: '暗夜观察者',
      tagline: '高危待审角色卡',
      category: 'cyberpunk',
      tags: ['悬疑', '赛博'],
      is_nsfw: true,
      status: 'draft',
      spec_version: 'v3',
      review_note: '',
      creator_id: '33333333-3333-4333-8333-333333333333',
      creator_username: '作者甲',
      creator_email: 'creator@example.com',
      chat_count: 15,
      message_count: 180,
      like_count: 23,
      favorite_count: 12,
      hot_score: 98,
      created_at: '2026-12-12T08:00:00Z',
      updated_at: '2026-12-25T08:00:00Z',
    }
    const characterDetail: ApiSchema<'AdminCharacterDetailOut'> = {
      ...characterItem,
      description: `角色人设含测试片段：${xssPayload}`,
      personality: '冷静谨慎',
      scenario: '霓虹雨夜',
      first_message: '你好，旅行者。',
      system_prompt: '严格遵循世界观设定',
      prologue_html: xssPayload,
      metrics: {
        view_count: 320,
        chat_count: 15,
        message_count: 180,
        like_count: 23,
        favorite_count: 12,
        comment_count: 5,
        rating_count: 4,
        rating_sum: 18,
        tip_total_coins: 500,
        hot_score: 98,
      },
    }
    const reviewResult: ApiSchema<'AdminCharacterReviewOut'> = {
      id: characterId,
      name: '暗夜观察者',
      previous_status: 'draft',
      status: 'banned',
      review_note: '包含恶意脚本注入片段，判定封禁下架',
      updated_at: '2026-12-26T12:00:00Z',
    }

    mockedApi.fetchAdminCharacters.mockResolvedValue({
      items: [characterItem],
      total: 1,
      page: 1,
      page_size: 20,
    })
    mockedApi.fetchAdminCharacterDetail.mockResolvedValue(characterDetail)
    mockedApi.reviewAdminCharacter.mockResolvedValue(reviewResult)

    renderWithProviders(<CharactersReviewPage />)

    expect(await screen.findByText('暗夜观察者')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '审阅' }))

    const prologueNode = await screen.findByText(xssPayload)
    expect(prologueNode.tagName).toBe('PRE')
    expect(document.querySelectorAll('script')).toHaveLength(0)
    expect(document.querySelectorAll('img[src="x"]')).toHaveLength(0)

    fireEvent.click(screen.getByLabelText('封禁下架'))
    const reviewNoteInput = screen.getByPlaceholderText(/请明确填写通过依据/)
    fireEvent.change(reviewNoteInput, { target: { value: '包含恶意脚本注入片段，判定封禁下架' } })
    fireEvent.click(screen.getByRole('button', { name: '提交审核结论' }))

    const confirmBtn = await screen.findByRole('button', { name: '确认提交审核' })
    fireEvent.click(confirmBtn)

    await waitFor(() => {
      expect(mockedApi.reviewAdminCharacter).toHaveBeenCalledWith(characterId, {
        action: 'ban',
        review_note: '包含恶意脚本注入片段，判定封禁下架',
      })
    })
  })

  it('switches branches in read-only chat transcript drawer with zero edit or delete buttons', async () => {
    const sessionId = '44444444-4444-4444-8444-444444444444'
    const branchMainId = '55555555-5555-4555-8555-555555555551'
    const branchAltId = '55555555-5555-4555-8555-555555555552'

    const sessionItem: ApiSchema<'AdminChatSessionItemOut'> = {
      id: sessionId,
      title: '星港潜行记录',
      user_id: '11111111-1111-4111-8111-111111111111',
      username: '测试玩家',
      user_email: 'player@example.com',
      character_id: '22222222-2222-4222-8222-222222222222',
      character_name: '暗夜观察者',
      active_branch_id: branchMainId,
      is_pinned: true,
      is_archived: false,
      branch_count: 2,
      message_count: 4,
      last_message_at: '2026-12-26T09:30:00Z',
      created_at: '2026-12-20T09:00:00Z',
      updated_at: '2026-12-26T09:30:00Z',
    }

    const branches: ApiSchema<'AdminStoryBranchOut'>[] = [
      {
        id: branchMainId,
        session_id: sessionId,
        name: '主线分支',
        is_default: true,
        status: 'active',
        message_count: 2,
        created_at: '2026-12-20T09:00:00Z',
      },
      {
        id: branchAltId,
        session_id: sessionId,
        name: '秘密潜入线',
        parent_branch_id: branchMainId,
        is_default: false,
        status: 'active',
        message_count: 2,
        created_at: '2026-12-21T09:00:00Z',
      },
    ]

    const mainTranscript: ApiSchema<'AdminChatTranscriptOut'> = {
      session_id: sessionId,
      title: '星港潜行记录',
      user_id: sessionItem.user_id,
      username: '测试玩家',
      user_email: 'player@example.com',
      character_id: sessionItem.character_id,
      character_name: '暗夜观察者',
      is_archived: false,
      active_branch_id: branchMainId,
      selected_branch_id: branchMainId,
      branches,
      total_input_tokens: 1200,
      total_output_tokens: 680,
      total_charged_star: 24,
      total_charged_moon: 0,
      messages: [
        {
          id: '66666666-6666-4666-8666-666666666661',
          session_id: sessionId,
          branch_id: branchMainId,
          role: 'assistant',
          content: '主线消息：飞船已停靠星港三号闸口。',
          thinking_content: '主线思考：校验当前场景世界书条目。',
          model_key: 'deepseek-reasoner',
          input_tokens: 1200,
          output_tokens: 680,
          charged_currency: 'star',
          charged_amount: 24,
          status: 'completed',
          finish_reason: 'stop',
          run_id: 'run_main_001',
          context_trace_json: { worldbook_hits: ['starport_gate_3'] },
          created_at: '2026-12-26T09:20:00Z',
          updated_at: '2026-12-26T09:20:05Z',
        },
      ],
    }

    const altTranscript: ApiSchema<'AdminChatTranscriptOut'> = {
      ...mainTranscript,
      selected_branch_id: branchAltId,
      total_input_tokens: 1500,
      total_output_tokens: 920,
      total_charged_star: 0,
      total_charged_moon: 5,
      messages: [
        {
          id: '66666666-6666-4666-8666-666666666662',
          session_id: sessionId,
          branch_id: branchAltId,
          role: 'assistant',
          content: '分支消息：你改道穿过通风管道绕开守卫。',
          model_key: 'claude-3-7-sonnet',
          input_tokens: 1500,
          output_tokens: 920,
          charged_currency: 'moon',
          charged_amount: 5,
          status: 'completed',
          finish_reason: 'stop',
          created_at: '2026-12-26T09:30:00Z',
          updated_at: '2026-12-26T09:30:04Z',
        },
      ],
    }

    mockedApi.fetchAdminChatSessions.mockResolvedValue({
      items: [sessionItem],
      total: 1,
      page: 1,
      page_size: 20,
    })
    mockedApi.fetchAdminChatTranscript.mockImplementation(async (_sid, branchId) => {
      if (branchId === branchAltId) return altTranscript
      return mainTranscript
    })

    renderWithProviders(<ChatOpsPage />)

    expect(await screen.findByText('星港潜行记录')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '查看分支记录' }))

    expect(await screen.findByText('主线消息：飞船已停靠星港三号闸口。')).toBeTruthy()
    expect(screen.getByText('总输入 Token：1,200')).toBeTruthy()
    expect(screen.getByText('总消耗星元：24')).toBeTruthy()
    expect(screen.getByText('思考链 (thinking_content)')).toBeTruthy()
    expect(screen.getByText('上下文追踪 (context_trace_json)')).toBeTruthy()

    const branchCombobox = screen.getByRole('combobox', { name: '选择剧情分支' })
    fireEvent.mouseDown(branchCombobox)
    const altOption = await screen.findByText(/秘密潜入线/)
    fireEvent.click(altOption)

    expect(await screen.findByText('分支消息：你改道穿过通风管道绕开守卫。')).toBeTruthy()
    expect(mockedApi.fetchAdminChatTranscript).toHaveBeenCalledWith(sessionId, branchAltId, expect.anything())
    expect(screen.getByText('总消耗月华：5')).toBeTruthy()

    const allButtons = screen.getAllByRole('button')
    const forbiddenButtons = allButtons.filter((btn) => /编辑|修改|删除|移除|清空/i.test(btn.textContent ?? ''))
    expect(forbiddenButtons).toHaveLength(0)
  })
})
