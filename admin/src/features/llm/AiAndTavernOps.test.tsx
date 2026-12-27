import '@ant-design/v5-patch-for-react-19'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App, ConfigProvider } from 'antd'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { TavernOpsPage } from '@/features/tavern/TavernOpsPage'
import * as adminAiApi from '@/services/adminAiApi'
import { useAdminAuthStore } from '@/stores/adminAuthStore'
import type { ApiSchema } from '@/types/api'
import { LLMProvidersPage } from './LLMProvidersPage'

vi.mock('@/services/adminAiApi', () => ({
  fetchAdminLLMProviders: vi.fn(),
  createAdminLLMProvider: vi.fn(),
  updateAdminLLMProvider: vi.fn(),
  deleteAdminLLMProvider: vi.fn(),
  rotateAdminLLMProviderKeys: vi.fn(),
  probeAdminLLMProvider: vi.fn(),
  fetchAdminLLMModels: vi.fn(),
  createAdminLLMModel: vi.fn(),
  updateAdminLLMModel: vi.fn(),
  deleteAdminLLMModel: vi.fn(),
  runAdminLLMSandboxChat: vi.fn(),
  fetchAdminTavernPresets: vi.fn(),
  createAdminTavernPreset: vi.fn(),
  updateAdminTavernPreset: vi.fn(),
  deleteAdminTavernPreset: vi.fn(),
  runAdminRegexSandbox: vi.fn(),
  fetchAdminWorldBooks: vi.fn(),
  updateAdminWorldBookVisibility: vi.fn(),
}))

const MOCK_PROVIDER: ApiSchema<'AdminLLMProviderOut'> = {
  id: '11111111-1111-4111-8111-111111111111',
  name: 'openai-prod',
  provider_type: 'openai',
  base_url: 'https://api.openai.com/v1',
  api_key_masked: 'sk-****9999',
  has_api_key: true,
  allow_local_ollama: false,
  custom_headers_json: {},
  is_active: true,
  priority: 100,
  timeout_seconds: 60,
  last_health_status: 'unknown',
  last_health_checked_at: null,
  model_count: 3,
  created_at: '2026-12-20T00:00:00Z',
  updated_at: '2026-12-20T00:00:00Z',
}

const MOCK_PROBE_OUT: ApiSchema<'AdminLLMProbeOut'> = {
  provider_id: MOCK_PROVIDER.id,
  provider_name: MOCK_PROVIDER.name,
  health_status: 'healthy',
  http_status: 200,
  latency_ms: 42,
  detail: 'OpenAI 上游模型目录探活成功',
  checked_at: '2026-12-27T04:00:00Z',
}

const MOCK_PRESET: ApiSchema<'AdminTavernPresetOut'> = {
  id: '22222222-2222-4222-8222-222222222222',
  name: '叙梦默认系统预设',
  description: '系统级默认叙事与防回溯正则组合',
  scope: 'system',
  is_default: true,
  is_active: true,
  sampling_params_json: { temperature: 0.85, top_p: 0.95, max_tokens: 2048 },
  prompts_json: [{ identifier: 'main', role: 'system' }],
  prompt_order_json: [{ identifier: 'main', enabled: true }],
  regex_scripts_json: [],
  formatting_json: {},
  version: 3,
  created_at: '2026-12-20T00:00:00Z',
  updated_at: '2026-12-26T12:00:00Z',
}

const MOCK_WORLDBOOK: ApiSchema<'AdminWorldBookItemOut'> = {
  id: '33333333-3333-4333-8333-333333333333',
  name: '龙渊编年史',
  description: '架空王朝地理与势力词条全集',
  owner_user_id: '44444444-4444-4444-8444-444444444444',
  owner_username: 'chronicle_author',
  owner_email: 'author@example.com',
  character_id: '55555555-5555-4555-8555-555555555555',
  character_name: '林玄',
  is_public: true,
  scan_depth: 6,
  token_budget: 2048,
  recursive_scan: true,
  max_recursion_depth: 2,
  version: 4,
  entry_count: 18,
  enabled_entry_count: 15,
  embedded_entry_count: 12,
  total_tokens: 1460,
  created_at: '2026-12-20T00:00:00Z',
  updated_at: '2026-12-26T15:30:00Z',
}

function renderWithProviders(ui: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })

  return render(
    <ConfigProvider button={{ autoInsertSpace: false }}>
      <App>
        <QueryClientProvider client={queryClient}>
          <MemoryRouter>{ui}</MemoryRouter>
        </QueryClientProvider>
      </App>
    </ConfigProvider>,
  )
}

describe('LLM 渠道加密治理与酒馆/世界书风控模块', () => {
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
  })

  beforeEach(() => {
    vi.clearAllMocks()
    useAdminAuthStore.getState().setMePayload({
      profile: {
        id: '99999999-9999-4999-8999-999999999999',
        username: 'ops_ai_admin',
        email: 'ops@example.com',
        display_name: 'AI 治理管理员',
        is_super_admin: false,
        status: 'active',
        created_at: '2026-12-20T00:00:00Z',
      },
      permissions: ['admin:llm:read', 'admin:llm:write', 'admin:tavern:read', 'admin:tavern:write'],
      menus: [],
      roles: [],
    })
  })

  afterEach(() => {
    cleanup()
    useAdminAuthStore.getState().clearSession()
  })

  it('LLM 渠道列表仅展示脱敏掩码 sk-****9999，并支持触发安全探活与不回显明文编辑', async () => {
    const fetchProvidersMock = vi.mocked(adminAiApi.fetchAdminLLMProviders)
    const probeProviderMock = vi.mocked(adminAiApi.probeAdminLLMProvider)

    fetchProvidersMock.mockResolvedValue([MOCK_PROVIDER])
    probeProviderMock.mockResolvedValue(MOCK_PROBE_OUT)

    renderWithProviders(<LLMProvidersPage />)

    expect(await screen.findByText('openai-prod')).toBeTruthy()
    expect(screen.getByText('sk-****9999')).toBeTruthy()
    expect(screen.queryByText('sk-live-secret-plain-9999')).toBeNull()

    const probeBtn = screen.getByRole('button', { name: /探\s*活/ })
    fireEvent.click(probeBtn)

    await waitFor(() => {
      expect(probeProviderMock).toHaveBeenCalledWith(MOCK_PROVIDER.id)
    })

    expect(await screen.findByText(/OpenAI 上游模型目录探活成功/)).toBeTruthy()
    await waitFor(() => {
      expect(fetchProvidersMock).toHaveBeenCalledTimes(2)
    })

    const editBtn = screen.getByRole('button', { name: /编\s*辑/ })
    fireEvent.click(editBtn)

    const maskedBanner = await screen.findByTestId('provider-masked-key')
    expect(maskedBanner.textContent).toContain('sk-****9999')
    const passwordInput = screen.getByPlaceholderText('留空保持现有密文不变') as HTMLInputElement
    expect(passwordInput.value).toBe('')
  })

  it('TavernOpsPage 0.2s 正则安全沙箱在 timed_out=true 时展示红色防 ReDoS 熔断警告', async () => {
    vi.mocked(adminAiApi.fetchAdminTavernPresets).mockResolvedValue([MOCK_PRESET])
    const runRegexMock = vi.mocked(adminAiApi.runAdminRegexSandbox)
    runRegexMock.mockResolvedValue({
      matched_count: 0,
      output_text: 'aaaaaaaaaaaaaaaaaaaaaaaa!',
      timed_out: true,
      elapsed_ms: 201,
      detail: '正则执行超过 0.2s 安全上限已强制熔断',
    })

    renderWithProviders(<TavernOpsPage />)

    expect(await screen.findByText('叙梦默认系统预设')).toBeTruthy()

    const regexTab = screen.getByRole('tab', { name: '0.2s 正则安全沙箱' })
    fireEvent.click(regexTab)

    const patternInput = await screen.findByPlaceholderText('例如 <thinking>[\\s\\S]*?</thinking>')
    const sampleInput = screen.getByPlaceholderText('输入待验证的对话原文或可能触发回溯的压力测试样本')

    fireEvent.change(patternInput, { target: { value: '(a+)+$' } })
    fireEvent.change(sampleInput, { target: { value: 'aaaaaaaaaaaaaaaaaaaaaaaa!' } })

    const runBtn = screen.getByRole('button', { name: /执行 0\.2s 安全沙箱测试/ })
    fireEvent.click(runBtn)

    await waitFor(() => {
      expect(runRegexMock).toHaveBeenCalledWith({
        pattern: '(a+)+$',
        replacement: '',
        flags: [],
        sample_text: 'aaaaaaaaaaaaaaaaaaaaaaaa!',
      })
    })

    expect(await screen.findByText('已触发 0.2s 防 ReDoS 超时熔断保护')).toBeTruthy()
    expect(screen.getByText('201 ms')).toBeTruthy()
  })

  it('TavernOpsPage 全站世界书风控支持带必填审计原因的可见性切换', async () => {
    vi.mocked(adminAiApi.fetchAdminTavernPresets).mockResolvedValue([MOCK_PRESET])
    const fetchWorldBooksMock = vi.mocked(adminAiApi.fetchAdminWorldBooks)
    const updateVisibilityMock = vi.mocked(adminAiApi.updateAdminWorldBookVisibility)

    fetchWorldBooksMock.mockResolvedValue({
      items: [MOCK_WORLDBOOK],
      total: 1,
      page: 1,
      page_size: 20,
      has_more: false,
    })
    updateVisibilityMock.mockResolvedValue({
      id: MOCK_WORLDBOOK.id,
      name: MOCK_WORLDBOOK.name,
      previous_is_public: true,
      is_public: false,
      version: 5,
      updated_at: '2026-12-27T04:10:00Z',
    })

    renderWithProviders(<TavernOpsPage />)

    const worldBooksTab = await screen.findByRole('tab', { name: '全站世界书风控' })
    fireEvent.click(worldBooksTab)

    expect(await screen.findByText('龙渊编年史')).toBeTruthy()
    expect(screen.getByText('公开可见')).toBeTruthy()

    const toggleBtn = screen.getByRole('button', { name: /调整可见性/ })
    fireEvent.click(toggleBtn)

    const reasonInput = await screen.findByPlaceholderText('请填写违规词条说明、举报工单号或恢复公开的复核依据')
    fireEvent.change(reasonInput, { target: { value: '包含违规外链，临时合规下架' } })

    const submitBtn = screen.getByRole('button', { name: /提交变更/ })
    fireEvent.click(submitBtn)

    await waitFor(() => {
      expect(updateVisibilityMock).toHaveBeenCalledWith(MOCK_WORLDBOOK.id, {
        is_public: false,
        reason: '包含违规外链，临时合规下架',
      })
    })

    await waitFor(() => {
      expect(fetchWorldBooksMock).toHaveBeenCalledTimes(2)
    })
  })
})
