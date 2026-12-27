import '@ant-design/v5-patch-for-react-19'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App as AntdApp, ConfigProvider } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { FinancePage } from '@/features/finance/FinancePage'
import * as adminOpsApi from '@/services/adminOpsApi'
import { useAdminAuthStore } from '@/stores/adminAuthStore'
import type { ApiSchema } from '@/types/api'
import { AuditLogsPage } from './AuditLogsPage'

vi.mock('@/services/adminOpsApi', () => ({
  fetchAdminFinanceTransactions: vi.fn(),
  adjustAdminWallet: vi.fn(),
  refundAdminTransaction: vi.fn(),
  fetchAdminAuditLogs: vi.fn(),
}))

const mockedFetchFinance = vi.mocked(adminOpsApi.fetchAdminFinanceTransactions)
const mockedFetchAuditLogs = vi.mocked(adminOpsApi.fetchAdminAuditLogs)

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
  if (typeof globalThis.ResizeObserver === 'undefined') {
    globalThis.ResizeObserver = class ResizeObserver {
      observe() {
        return undefined
      }
      unobserve() {
        return undefined
      }
      disconnect() {
        return undefined
      }
    }
  }
})

function setAdminPermissions(permissions: string[], isSuperAdmin = false) {
  useAdminAuthStore.getState().setMePayload({
    profile: {
      id: '11111111-1111-4111-8111-111111111111',
      username: 'finance_auditor',
      email: 'auditor@example.com',
      display_name: '财务与审计专员',
      is_super_admin: isSuperAdmin,
      status: 'active',
      created_at: '2026-12-20T00:00:00Z',
    },
    permissions,
    menus: [],
    roles: [],
  })
}

function renderWithProviders(ui: ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
        gcTime: 0,
      },
    },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <ConfigProvider locale={zhCN} button={{ autoInsertSpace: false }}>
        <AntdApp>
          <MemoryRouter>{ui}</MemoryRouter>
        </AntdApp>
      </ConfigProvider>
    </QueryClientProvider>,
  )
}

const SAMPLE_WALLET_TRANSACTIONS: ApiSchema<'AdminWalletTransactionOut'>[] = [
  {
    id: 'aaaa1111-1111-4111-8111-111111111111',
    user_id: 'bbbb2222-2222-4222-8222-222222222222',
    username: 'alice_story',
    user_email: 'alice@example.com',
    tx_type: 'chat_freeze',
    currency: 'star',
    amount: -120,
    balance_after: 880,
    idempotency_key: 'chat-freeze-req-001',
    description: '对话流式扣费冻结',
    created_at: '2026-12-26T10:15:00Z',
  },
  {
    id: 'cccc3333-3333-4333-8333-333333333333',
    user_id: 'dddd4444-4444-4444-8444-444444444444',
    username: 'bob_writer',
    user_email: 'bob@example.com',
    tx_type: 'daily_checkin',
    currency: 'moon',
    amount: 50,
    balance_after: 250,
    idempotency_key: 'checkin-20261226-bob',
    description: '每日签到奖励',
    created_at: '2026-12-26T09:00:00Z',
  },
]

const SAMPLE_AUDIT_LOGS: ApiSchema<'AuditLogOut'>[] = [
  {
    id: 'eeee5555-5555-4555-8555-555555555555',
    actor_type: 'admin',
    actor_id: '11111111-1111-4111-8111-111111111111',
    actor_name: 'ops_root',
    action: 'admin.finance.adjust',
    resource_type: 'wallet_transaction',
    resource_id: 'aaaa1111-1111-4111-8111-111111111111',
    status: 'success',
    ip_address: '10.0.0.12',
    user_agent: 'Mozilla/5.0 AdminConsole/2.0',
    request_id: 'req-audit-20261226-001',
    detail_json: {
      currency: 'star',
      delta: 500,
      reason: '工单补偿',
      verified: true,
    },
    created_at: '2026-12-26T11:20:30Z',
  },
  {
    id: 'ffff6666-6666-4666-8666-666666666666',
    actor_type: 'client',
    actor_id: 'bbbb2222-2222-4222-8222-222222222222',
    actor_name: 'alice_story',
    action: 'client.auth.login',
    resource_type: 'session',
    resource_id: 'sess-9988',
    status: 'denied',
    ip_address: '198.51.100.24',
    user_agent: 'SpikeWeb/2.0',
    request_id: 'req-audit-20261226-002',
    detail_json: {
      reason: 'invalid_password',
      attempts: 3,
    },
    created_at: '2026-12-26T11:10:00Z',
  },
  {
    id: '99997777-7777-4777-8777-777777777777',
    actor_type: 'system',
    actor_id: null,
    actor_name: 'billing_reconciler',
    action: 'system.ledger.reconcile',
    resource_type: 'wallet_ledger',
    resource_id: 'batch-20261226',
    status: 'failed',
    ip_address: '127.0.0.1',
    user_agent: 'SpikeWorker/2.0',
    request_id: 'req-audit-20261226-003',
    detail_json: {
      error_code: 'RECONCILE_TIMEOUT',
      retried: false,
    },
    created_at: '2026-12-26T11:00:00Z',
  },
]

describe('FinancePage 资金账本与权限守卫', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useAdminAuthStore.getState().clearSession()
    mockedFetchFinance.mockResolvedValue({
      items: SAMPLE_WALLET_TRANSACTIONS,
      total: SAMPLE_WALLET_TRANSACTIONS.length,
      page: 1,
      page_size: 20,
    })
  })

  afterEach(() => {
    cleanup()
  })

  it('展示流水列表且在缺少 admin:finance:adjust 权限时隐藏人工资金调账按钮 (fail-closed)', async () => {
    setAdminPermissions(['admin:finance:read'])
    renderWithProviders(<FinancePage />)

    expect(await screen.findByText('alice_story')).toBeTruthy()
    expect(screen.getByText('bob_writer')).toBeTruthy()
    expect(screen.getByText('-120')).toBeTruthy()
    expect(screen.getByText('+50')).toBeTruthy()
    expect(screen.getByText('chat-freeze-req-001')).toBeTruthy()

    expect(screen.queryByRole('button', { name: /人工资金调账/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /反向冲正/ })).toBeNull()
  })

  it('拥有调账与冲正权限时可打开调账弹窗并展示唯一 Idempotency-Key，且仅为扣费流水展示反向冲正按钮', async () => {
    setAdminPermissions(['admin:finance:read', 'admin:finance:adjust', 'admin:finance:refund'])
    renderWithProviders(<FinancePage />)

    expect(await screen.findByText('alice_story')).toBeTruthy()

    const adjustBtn = screen.getByRole('button', { name: /人工资金调账/ })
    expect(adjustBtn).toBeTruthy()

    const refundButtons = screen.getAllByRole('button', { name: /反向冲正/ })
    expect(refundButtons).toHaveLength(1)

    fireEvent.click(adjustBtn)

    const firstKeyNode = await screen.findByTestId('adjust-idempotency-key')
    const firstKey = firstKeyNode.textContent?.trim() ?? ''
    expect(firstKey).toMatch(/^adjust-/)

    fireEvent.click(screen.getByRole('button', { name: '取消' }))
    fireEvent.click(adjustBtn)

    await waitFor(() => {
      const nextKey = screen.getByTestId('adjust-idempotency-key').textContent?.trim() ?? ''
      expect(nextKey).toMatch(/^adjust-/)
      expect(nextKey).not.toBe(firstKey)
    })

    fireEvent.click(screen.getByRole('button', { name: '取消' }))
    fireEvent.click(refundButtons[0]!)
    const refundKeyNode = await screen.findByTestId('refund-idempotency-key')
    expect(refundKeyNode.textContent?.trim()).toMatch(/^refund-/)
  })
})

describe('AuditLogsPage 不可篡改审计日志只读检索台', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useAdminAuthStore.getState().clearSession()
    setAdminPermissions(['admin:audit:read'])
    mockedFetchAuditLogs.mockResolvedValue({
      items: SAMPLE_AUDIT_LOGS,
      total: SAMPLE_AUDIT_LOGS.length,
      page: 1,
      page_size: 20,
    })
  })

  afterEach(() => {
    cleanup()
  })

  it('渲染只读审计列表与不可篡改声明，且页面中不存在任何删除/编辑/修改按钮', async () => {
    renderWithProviders(<AuditLogsPage />)

    expect(
      screen.getByText('不可篡改安全审计日志 · 仅支持只读检索（数据库层已收回运行时账号修改与删除权限）'),
    ).toBeTruthy()

    expect(await screen.findByText('admin.finance.adjust')).toBeTruthy()
    expect(screen.getByText('ops_root')).toBeTruthy()
    expect(screen.getByText('req-audit-20261226-001')).toBeTruthy()
    expect(screen.getByText('10.0.0.12')).toBeTruthy()
    expect(screen.getByText('成功')).toBeTruthy()
    expect(screen.getByText('拒绝')).toBeTruthy()
    expect(screen.getByText('失败')).toBeTruthy()

    const allButtons = screen.getAllByRole('button')
    const forbiddenButtons = allButtons.filter((btn) =>
      /删除|编辑|修改|清空/.test(btn.textContent ?? btn.getAttribute('aria-label') ?? ''),
    )
    expect(forbiddenButtons).toHaveLength(0)
  })

  it('支持多维筛选查询与重置，并点击查看详情打开只读 AuditDetailDrawer', async () => {
    renderWithProviders(<AuditLogsPage />)

    expect(await screen.findByText('admin.finance.adjust')).toBeTruthy()

    const actorNameInput = screen.getByPlaceholderText('按操作主体名称检索')
    const actionInput = screen.getByPlaceholderText('例如 admin.finance.adjust')
    const resourceInput = screen.getByPlaceholderText('例如 wallet_transaction')
    const requestIdInput = screen.getByPlaceholderText('按 X-Request-ID 检索')

    fireEvent.change(actorNameInput, { target: { value: 'ops_root' } })
    fireEvent.change(actionInput, { target: { value: 'admin.finance.adjust' } })
    fireEvent.change(resourceInput, { target: { value: 'wallet_transaction' } })
    fireEvent.change(requestIdInput, { target: { value: 'req-audit-20261226-001' } })

    fireEvent.click(screen.getByRole('button', { name: /查询/ }))

    await waitFor(() => {
      expect(mockedFetchAuditLogs).toHaveBeenCalledWith(
        expect.objectContaining({
          page: 1,
          page_size: 20,
          actor_name: 'ops_root',
          action: 'admin.finance.adjust',
          resource_type: 'wallet_transaction',
          request_id: 'req-audit-20261226-001',
        }),
        expect.any(AbortSignal),
      )
    })

    const detailButtons = screen.getAllByRole('button', { name: /查看详情/ })
    expect(detailButtons).toHaveLength(3)

    fireEvent.click(detailButtons[0]!)

    const drawerTitle = await screen.findByText('安全审计日志详情')
    expect(drawerTitle).toBeTruthy()

    const jsonPre = await screen.findByTestId('audit-detail-json')
    expect(jsonPre.textContent).toContain('"currency": "star"')
    expect(jsonPre.textContent).toContain('"reason": "工单补偿"')
    expect(screen.getByText('Mozilla/5.0 AdminConsole/2.0')).toBeTruthy()
    expect(screen.getByText('eeee5555-5555-4555-8555-555555555555')).toBeTruthy()

    const dialog = screen.getByRole('dialog')
    expect(within(dialog).getByRole('button', { name: /复制 JSON/ })).toBeTruthy()

    const buttonsWithDrawerOpen = screen.getAllByRole('button')
    const forbiddenWithDrawerOpen = buttonsWithDrawerOpen.filter((btn) =>
      /删除|编辑|修改|清空/.test(btn.textContent ?? btn.getAttribute('aria-label') ?? ''),
    )
    expect(forbiddenWithDrawerOpen).toHaveLength(0)

    fireEvent.click(screen.getByRole('button', { name: '重置' }))
    await waitFor(() => {
      expect(mockedFetchAuditLogs).toHaveBeenLastCalledWith({ page: 1, page_size: 20 }, expect.any(AbortSignal))
    })
  })
})
