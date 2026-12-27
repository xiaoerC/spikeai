import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ProfilePage } from '@/features/profile/ProfilePage'
import { useAuthStore } from '@/stores/authStore'
import type { ApiSchema } from '@/types/api'

const mockFetchMyProfile = vi.fn()
const mockFetchWalletBalance = vi.fn()
const mockFetchMyInvites = vi.fn()
const mockFetchWalletTransactions = vi.fn()
const mockClaimDailyCheckin = vi.fn()
const mockToastSuccess = vi.fn()
const mockToastError = vi.fn()

vi.mock('@/services/userWalletApi', () => ({
  fetchMyProfile: (...args: unknown[]) => mockFetchMyProfile(...args),
  fetchWalletBalance: (...args: unknown[]) => mockFetchWalletBalance(...args),
  fetchMyInvites: (...args: unknown[]) => mockFetchMyInvites(...args),
  fetchWalletTransactions: (...args: unknown[]) => mockFetchWalletTransactions(...args),
  claimDailyCheckin: (...args: unknown[]) => mockClaimDailyCheckin(...args),
  updateMyProfile: vi.fn(),
}))

vi.mock('sonner', () => ({
  toast: {
    success: (...args: unknown[]) => mockToastSuccess(...args),
    error: (...args: unknown[]) => mockToastError(...args),
  },
}))

const MOCK_PROFILE: ApiSchema<'UserProfileData'> = {
  user_id: '11111111-1111-4111-8111-111111111111',
  email: 'dreamer@naro.test',
  username: '夜航叙梦人',
  is_custom_username: true,
  avatar_url: '',
  bio: '偏爱暗夜悬疑与长线群像世界观',
  invite_code: 'NARO8888',
  vip_level: 1,
  player_level: 4,
  player_xp: 3450,
  creator_level: 2,
  creator_xp: 1200,
  badges: ['先驱者'],
  star_coins: 1280,
  moon_gems: 45,
  created_at: '2026-01-15T08:00:00Z',
}

const MOCK_INVITES: ApiSchema<'InviteSummaryData'> = {
  invite_code: 'NARO8888',
  invited_count: 4,
  reward_per_invite: 100,
  total_reward_star_coins: 400,
  invited_by_code: null,
}

const MOCK_TX_PAGE: ApiSchema<'PaginatedData_WalletTransactionData_'> = {
  items: [
    {
      id: 'tx-1',
      user_id: MOCK_PROFILE.user_id,
      tx_type: 'daily_checkin',
      currency: 'star',
      amount: 50,
      balance_after: 1280,
      idempotency_key: 'checkin-001',
      description: '每日签到奖励 (连续第 3 天)',
      reference_type: 'daily_checkin',
      reference_id: '2026-02-01',
      created_at: '2026-02-01T09:00:00Z',
    },
    {
      id: 'tx-2',
      user_id: MOCK_PROFILE.user_id,
      tx_type: 'tip_send',
      currency: 'moon',
      amount: -10,
      balance_after: 45,
      idempotency_key: 'tip-002',
      description: '打赏创作者角色卡',
      reference_type: 'character',
      reference_id: 'char-01',
      created_at: '2026-02-01T08:30:00Z',
    },
  ],
  total: 2,
  page: 1,
  page_size: 10,
  has_more: false,
}

function renderProfilePage() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/profile']}>
        <ProfilePage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('ProfilePage', () => {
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

  it('未登录时渲染账户权益与登录引导，点击主按钮打开登录弹窗', () => {
    renderProfilePage()

    expect(screen.getByText('登录解锁你的星元账本与成长档案')).toBeTruthy()
    const loginBtn = screen.getByRole('button', { name: /登录 \/ 注册/ })
    fireEvent.click(loginBtn)

    expect(useAuthStore.getState().authModalOpen).toBe(true)
    expect(useAuthStore.getState().authModalMode).toBe('login')
    expect(mockFetchWalletBalance).not.toHaveBeenCalled()
  })

  it('已登录时正确渲染星元与月华余额、专属邀请码及资金流水', async () => {
    const walletData: ApiSchema<'WalletBalanceData'> = {
      user_id: MOCK_PROFILE.user_id,
      star_coins: 1280,
      moon_gems: 45,
      checked_in_today: false,
      consecutive_checkin_days: 3,
      version: 5,
    }

    mockFetchMyProfile.mockResolvedValue(MOCK_PROFILE)
    mockFetchWalletBalance.mockResolvedValue(walletData)
    mockFetchMyInvites.mockResolvedValue(MOCK_INVITES)
    mockFetchWalletTransactions.mockResolvedValue(MOCK_TX_PAGE)

    useAuthStore.setState({
      accessToken: 'mock-access-token',
      user: MOCK_PROFILE,
      hydrated: true,
    })

    renderProfilePage()

    await waitFor(() => {
      expect(screen.getByText('1,280')).toBeTruthy()
      expect(screen.getByText('45')).toBeTruthy()
      expect(screen.getByText('NARO8888')).toBeTruthy()
      expect(screen.getByText('4 人')).toBeTruthy()
      expect(screen.getByText('+400')).toBeTruthy()
      expect(screen.getByText('每日签到奖励 (连续第 3 天)')).toBeTruthy()
    })
  })

  it('点击每日签到调用 claimDailyCheckin，更新已签到态、余额并弹出祝贺提示', async () => {
    let walletState: ApiSchema<'WalletBalanceData'> = {
      user_id: MOCK_PROFILE.user_id,
      star_coins: 1280,
      moon_gems: 45,
      checked_in_today: false,
      consecutive_checkin_days: 6,
      version: 5,
    }

    const checkinResult: ApiSchema<'DailyCheckinData'> = {
      checkin_date: '2026-02-02',
      consecutive_days: 7,
      is_streak_bonus: true,
      player_xp_gained: 20,
      reward_star_coins: 100,
      star_coins_balance: 1380,
      transaction_id: 'tx-checkin-7',
    }

    mockFetchMyProfile.mockResolvedValue(MOCK_PROFILE)
    mockFetchWalletBalance.mockImplementation(async () => walletState)
    mockFetchMyInvites.mockResolvedValue(MOCK_INVITES)
    mockFetchWalletTransactions.mockResolvedValue(MOCK_TX_PAGE)
    mockClaimDailyCheckin.mockImplementation(async () => {
      walletState = {
        ...walletState,
        star_coins: checkinResult.star_coins_balance,
        checked_in_today: true,
        consecutive_checkin_days: checkinResult.consecutive_days,
        version: walletState.version + 1,
      }
      return checkinResult
    })

    useAuthStore.setState({
      accessToken: 'mock-access-token',
      user: MOCK_PROFILE,
      hydrated: true,
    })

    renderProfilePage()

    const checkinButton = await screen.findByRole('button', { name: /每日签到/ })
    fireEvent.click(checkinButton)

    await waitFor(() => {
      expect(mockClaimDailyCheckin).toHaveBeenCalledTimes(1)
      const [passedKey] = mockClaimDailyCheckin.mock.calls[0] as [string]
      expect(passedKey.startsWith('checkin-')).toBe(true)
    })

    await waitFor(() => {
      const doneButton = screen.getByRole('button', { name: /今日已签到/ }) as HTMLButtonElement
      expect(doneButton.disabled).toBe(true)
      expect(screen.getByText('1,380')).toBeTruthy()
      expect(screen.getByText('已连续 7 天')).toBeTruthy()
      expect(mockToastSuccess).toHaveBeenCalledWith(expect.stringContaining('+100 星元'))
    })
  })

  it('切换资金流水币种筛选时按对应币种重新请求接口', async () => {
    mockFetchMyProfile.mockResolvedValue(MOCK_PROFILE)
    mockFetchWalletBalance.mockResolvedValue({
      user_id: MOCK_PROFILE.user_id,
      star_coins: 1280,
      moon_gems: 45,
      checked_in_today: true,
      consecutive_checkin_days: 2,
      version: 6,
    })
    mockFetchMyInvites.mockResolvedValue(MOCK_INVITES)
    mockFetchWalletTransactions.mockResolvedValue(MOCK_TX_PAGE)

    useAuthStore.setState({
      accessToken: 'mock-access-token',
      user: MOCK_PROFILE,
      hydrated: true,
    })

    renderProfilePage()

    await waitFor(() => {
      expect(mockFetchWalletTransactions).toHaveBeenCalledWith({ page: 1, page_size: 10 }, expect.anything())
    })

    const filterGroup = screen.getByRole('group', { name: '按币种筛选流水' })
    fireEvent.click(within(filterGroup).getByRole('button', { name: '星元' }))

    await waitFor(() => {
      expect(mockFetchWalletTransactions).toHaveBeenCalledWith(
        { page: 1, page_size: 10, currency: 'star' },
        expect.anything(),
      )
    })

    fireEvent.click(within(filterGroup).getByRole('button', { name: '月华' }))

    await waitFor(() => {
      expect(mockFetchWalletTransactions).toHaveBeenCalledWith(
        { page: 1, page_size: 10, currency: 'moon' },
        expect.anything(),
      )
    })
  })
})
