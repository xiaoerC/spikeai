import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App as AntdApp } from 'antd'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { AdminDashboardPage } from '@/features/dashboard/AdminDashboardPage'
import { RbacPage } from '@/features/rbac/RbacPage'
import { fetchDashboardOverview } from '@/services/adminOpsApi'
import { fetchAdminUsers, fetchDepartments, fetchPermissions, fetchRoles } from '@/services/adminRbacApi'
import { fetchHealth, fetchReady } from '@/services/http'
import { useAdminAuthStore } from '@/stores/adminAuthStore'
import type { ApiSchema } from '@/types/api'

vi.mock('@/services/adminOpsApi', () => ({
  fetchDashboardOverview: vi.fn(),
}))

vi.mock('@/services/http', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/services/http')>()
  return {
    ...actual,
    fetchHealth: vi.fn(),
    fetchReady: vi.fn(),
  }
})

vi.mock('@/services/adminRbacApi', () => ({
  fetchDepartments: vi.fn(),
  createDepartment: vi.fn(),
  updateDepartment: vi.fn(),
  deleteDepartment: vi.fn(),
  fetchPermissions: vi.fn(),
  fetchRoles: vi.fn(),
  createRole: vi.fn(),
  updateRole: vi.fn(),
  deleteRole: vi.fn(),
  fetchAdminUsers: vi.fn(),
  createAdminUser: vi.fn(),
  updateAdminUser: vi.fn(),
  resetAdminUserPassword: vi.fn(),
}))

const mockedFetchDashboardOverview = vi.mocked(fetchDashboardOverview)
const mockedFetchHealth = vi.mocked(fetchHealth)
const mockedFetchReady = vi.mocked(fetchReady)
const mockedFetchDepartments = vi.mocked(fetchDepartments)
const mockedFetchPermissions = vi.mocked(fetchPermissions)
const mockedFetchRoles = vi.mocked(fetchRoles)
const mockedFetchAdminUsers = vi.mocked(fetchAdminUsers)

const MOCK_DEPARTMENTS: ApiSchema<'DepartmentNode'>[] = [
  {
    id: '10000000-0000-4000-8000-000000000001',
    code: 'dept_eng',
    name: '研发中心',
    parent_id: null,
    sort_order: 10,
    status: 'active',
    created_at: '2026-12-20T00:00:00Z',
    updated_at: '2026-12-21T08:30:00Z',
    children: [
      {
        id: '10000000-0000-4000-8000-000000000002',
        code: 'dept_sec',
        name: '平台安全组',
        parent_id: '10000000-0000-4000-8000-000000000001',
        sort_order: 20,
        status: 'active',
        created_at: '2026-12-20T00:00:00Z',
        updated_at: '2026-12-21T09:00:00Z',
        children: [],
      },
    ],
  },
]

const MOCK_PERMISSIONS: ApiSchema<'PermissionNode'>[] = [
  {
    id: '20000000-0000-4000-8000-000000000001',
    code: 'admin:rbac',
    name: '权限治理中心',
    resource_type: 'menu',
    parent_id: null,
    route_path: '/rbac',
    sort_order: 10,
    status: 'active',
    children: [
      {
        id: '20000000-0000-4000-8000-000000000002',
        code: 'admin:rbac:role:read',
        name: '查看角色列表',
        resource_type: 'api',
        parent_id: '20000000-0000-4000-8000-000000000001',
        route_path: '',
        sort_order: 11,
        status: 'active',
        children: [],
      },
      {
        id: '20000000-0000-4000-8000-000000000003',
        code: 'admin:rbac:role:write',
        name: '编辑角色授权',
        resource_type: 'button',
        parent_id: '20000000-0000-4000-8000-000000000001',
        route_path: '',
        sort_order: 12,
        status: 'active',
        children: [],
      },
    ],
  },
]

const MOCK_ROLES: ApiSchema<'RoleOut'>[] = [
  {
    id: '30000000-0000-4000-8000-000000000001',
    code: 'super_admin',
    name: '系统超管',
    description: '平台内置超级管理员角色',
    is_system: true,
    status: 'active',
    permission_ids: ['20000000-0000-4000-8000-000000000001'],
    permission_codes: ['admin:rbac'],
    created_at: '2026-12-20T00:00:00Z',
    updated_at: '2026-12-21T08:00:00Z',
  },
  {
    id: '30000000-0000-4000-8000-000000000002',
    code: 'content_reviewer',
    name: '内容审核专员',
    description: '负责角色卡与内容合规审核',
    is_system: false,
    status: 'active',
    permission_ids: ['20000000-0000-4000-8000-000000000002'],
    permission_codes: ['admin:rbac:role:read'],
    created_at: '2026-12-20T00:00:00Z',
    updated_at: '2026-12-21T09:15:00Z',
  },
]

const MOCK_ADMIN_USERS: ApiSchema<'PaginatedData_AdminUserOut_'> = {
  items: [
    {
      id: '40000000-0000-4000-8000-000000000001',
      username: 'ops_auditor',
      email: 'auditor@spikeai.test',
      display_name: '审计专员',
      avatar_url: '',
      department_id: '10000000-0000-4000-8000-000000000001',
      department_name: '研发中心',
      is_super_admin: false,
      status: 'active',
      token_version: 3,
      last_login_at: '2026-12-25T10:00:00Z',
      roles: [
        {
          id: '30000000-0000-4000-8000-000000000002',
          code: 'content_reviewer',
          name: '内容审核专员',
          is_system: false,
          status: 'active',
        },
      ],
      created_at: '2026-12-20T00:00:00Z',
      updated_at: '2026-12-25T10:00:00Z',
    },
  ],
  total: 1,
  page: 1,
  page_size: 20,
  has_more: false,
}

function renderWithProviders(ui: ReactNode) {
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
      <AntdApp>
        <MemoryRouter>{ui}</MemoryRouter>
      </AntdApp>
    </QueryClientProvider>,
  )
}

function setAdminPermissions(permissions: string[], isSuperAdmin = false) {
  useAdminAuthStore.getState().setMePayload({
    profile: {
      id: '90000000-0000-4000-8000-000000000001',
      username: isSuperAdmin ? 'root_admin' : 'readonly_ops',
      email: 'admin@spikeai.test',
      display_name: isSuperAdmin ? '超级管理员' : '只读运营',
      is_super_admin: isSuperAdmin,
      status: 'active',
      created_at: '2026-12-20T00:00:00Z',
    },
    permissions,
    menus: [],
    roles: [],
  })
}

beforeAll(() => {
  if (typeof window.matchMedia !== 'function') {
    Object.defineProperty(window, 'matchMedia', {
      writable: true,
      value: (query: string) => ({
        matches: false,
        media: query,
        onchange: null,
        addListener: vi.fn(),
        removeListener: vi.fn(),
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        dispatchEvent: vi.fn(),
      }),
    })
  }
  if (typeof globalThis.ResizeObserver === 'undefined') {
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
  mockedFetchDepartments.mockResolvedValue(MOCK_DEPARTMENTS)
  mockedFetchPermissions.mockResolvedValue(MOCK_PERMISSIONS)
  mockedFetchRoles.mockResolvedValue(MOCK_ROLES)
  mockedFetchAdminUsers.mockResolvedValue(MOCK_ADMIN_USERS)
})

afterEach(() => {
  cleanup()
})

describe('AdminDashboardPage', () => {
  it('renders live KPI overview metrics, probes, and 7-day trend rows', async () => {
    mockedFetchDashboardOverview.mockResolvedValue({
      total_users: 1280,
      today_new_users: 42,
      published_characters: 315,
      draft_characters: 18,
      banned_characters: 4,
      total_chat_sessions: 9600,
      total_chat_messages: 142500,
      total_star_coins_circulation: 256000,
      total_moon_gems_circulation: 8400,
      active_llm_providers: 6,
      enabled_llm_models: 19,
      generated_at: '2026-12-26T12:00:00Z',
      trend_7d: [
        {
          day: '2026-12-25',
          new_users: 21,
          chat_messages: 4320,
          star_volume: 12500,
          moon_volume: 420,
        },
        {
          day: '2026-12-26',
          new_users: 42,
          chat_messages: 6180,
          star_volume: 19800,
          moon_volume: 680,
        },
      ],
    })
    mockedFetchHealth.mockResolvedValue({
      status: 'ok',
      service: 'spikeai-backend',
      version: '2.0.0',
      env: 'test',
      timestamp: '2026-12-26T12:00:00Z',
    })
    mockedFetchReady.mockResolvedValue({
      status: 'ready',
      service: 'spikeai-backend',
      version: '2.0.0',
      timestamp: '2026-12-26T12:00:00Z',
      postgres: { status: 'ok', latency_ms: 4, detail: '' },
      redis: { status: 'ok', latency_ms: 2, detail: '' },
    })

    renderWithProviders(<AdminDashboardPage />)

    await waitFor(() => {
      expect(screen.getByText('1,280')).toBeTruthy()
    })

    expect(screen.getByText('总 C 端用户')).toBeTruthy()
    expect(screen.getByText('今日新增 +42')).toBeTruthy()
    expect(screen.getByText('256,000')).toBeTruthy()
    expect(screen.getByText('8,400')).toBeTruthy()
    expect(screen.getByText('API 存活 · test')).toBeTruthy()
    expect(screen.getByText('PG 4ms · Redis 2ms')).toBeTruthy()

    expect(screen.getByText('近 7 日新增用户与资金流水趋势')).toBeTruthy()
    expect(screen.getByText('2026-12-25')).toBeTruthy()
    expect(screen.getByText('2026-12-26')).toBeTruthy()
    expect(screen.getByText('7 日新增用户 63')).toBeTruthy()
    expect(screen.getByText('7 日星元流水 32,300')).toBeTruthy()
  })
})

describe('RbacPage fail-closed RBAC and tab switching', () => {
  it('renders 403 card when admin has no RBAC read permissions', () => {
    setAdminPermissions(['admin:dashboard:read'], false)

    renderWithProviders(<RbacPage />)

    expect(screen.getByText('403 · 无权访问动态权限治理中心')).toBeTruthy()
    expect(mockedFetchDepartments).not.toHaveBeenCalled()
    expect(mockedFetchRoles).not.toHaveBeenCalled()
  })

  it('hides write buttons fail-closed and switches tabs to display roles and admin users', async () => {
    setAdminPermissions(['admin:rbac:department:read', 'admin:rbac:role:read', 'admin:rbac:user:read'], false)

    renderWithProviders(<RbacPage defaultTab="departments" />)

    await waitFor(() => {
      expect(screen.getByText('研发中心')).toBeTruthy()
    })

    expect(screen.getByText('平台安全组')).toBeTruthy()
    expect(screen.queryByText('权限目录')).toBeNull()
    expect(screen.queryByRole('button', { name: /新建根部门/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /新增子部门/ })).toBeNull()

    fireEvent.click(screen.getByRole('tab', { name: /角色与授权/ }))

    await waitFor(() => {
      expect(screen.getByText('系统超管')).toBeTruthy()
    })
    expect(screen.getByText('内容审核专员')).toBeTruthy()
    expect(screen.getByText('系统内置')).toBeTruthy()
    expect(screen.queryByRole('button', { name: /新建角色/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /编辑与授权/ })).toBeNull()

    fireEvent.click(screen.getByRole('tab', { name: /管理员账号/ }))

    await waitFor(() => {
      expect(screen.getByText('审计专员')).toBeTruthy()
    })
    expect(screen.getByText('@ops_auditor · v3')).toBeTruthy()
    expect(screen.getByText('auditor@spikeai.test')).toBeTruthy()
    expect(screen.queryByRole('button', { name: /新建管理员/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /重置密码/ })).toBeNull()
  })

  it('shows write actions for authorized admins, disables delete on system roles, and filters permission tree', async () => {
    setAdminPermissions([], true)

    renderWithProviders(<RbacPage defaultTab="roles" />)

    await waitFor(() => {
      expect(screen.getByText('系统超管')).toBeTruthy()
    })

    expect(screen.getByRole('button', { name: /新建角色/ })).toBeTruthy()
    const deleteButtons = screen.getAllByRole('button', { name: /删\s*除/ })
    expect(deleteButtons).toHaveLength(2)
    expect((deleteButtons[0] as HTMLButtonElement).disabled).toBe(true)
    expect((deleteButtons[1] as HTMLButtonElement).disabled).toBe(false)

    fireEvent.click(screen.getByRole('tab', { name: /权限目录/ }))

    await waitFor(() => {
      expect(screen.getByText('admin:rbac:role:read')).toBeTruthy()
    })
    const searchInput = screen.getByPlaceholderText('按权限名称、权限码或路由路径过滤')
    fireEvent.change(searchInput, { target: { value: 'role:write' } })

    await waitFor(() => {
      expect(screen.getByText('admin:rbac:role:write')).toBeTruthy()
      expect(screen.queryByText('admin:rbac:role:read')).toBeNull()
    })
  })
})
