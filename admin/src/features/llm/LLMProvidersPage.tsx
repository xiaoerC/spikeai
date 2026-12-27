import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Alert, App, Button, Table, Tabs, Tag, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { Activity, Copy, KeyRound, Pencil, Plus, RefreshCw, ServerCog, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { PermissionGuard } from '@/components/auth/PermissionGuard'
import {
  deleteAdminLLMProvider,
  fetchAdminLLMProviders,
  probeAdminLLMProvider,
  rotateAdminLLMProviderKeys,
} from '@/services/adminAiApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatDateTime, formatInteger, shortUuid } from '@/utils/format'
import { LLMSandboxTab } from './LLMSandboxTab'
import { ModelCatalogTab } from './ModelCatalogTab'
import { ProviderFormModal } from './ProviderFormModal'

const PROVIDER_TYPE_META: Record<ApiSchema<'ProviderType'>, { label: string; color: string }> = {
  openai: { label: 'OpenAI', color: 'blue' },
  anthropic: { label: 'Anthropic', color: 'purple' },
  gemini: { label: 'Gemini', color: 'cyan' },
  ollama: { label: 'Ollama', color: 'geekblue' },
}

const HEALTH_STATUS_META: Record<ApiSchema<'HealthStatus'>, { label: string; color: string }> = {
  healthy: { label: '健康', color: 'green' },
  degraded: { label: '降级', color: 'gold' },
  down: { label: '异常', color: 'red' },
  unknown: { label: '未探活', color: 'default' },
}

/**
 * 多协议加密 LLM 渠道、规范化模型目录与真实对话沙箱治理中心。
 * 所有渠道凭据在前端严格仅展示脱敏掩码，密钥轮换与渠道删除均执行二次确认。
 */
export function LLMProvidersPage() {
  const { message, modal } = App.useApp()
  const queryClient = useQueryClient()

  const [activeTab, setActiveTab] = useState<'providers' | 'models' | 'sandbox'>('providers')
  const [formOpen, setFormOpen] = useState(false)
  const [editingProvider, setEditingProvider] = useState<ApiSchema<'AdminLLMProviderOut'> | null>(null)
  const [probingId, setProbingId] = useState<string | null>(null)
  const [rotatingKeys, setRotatingKeys] = useState(false)
  const [lastProbe, setLastProbe] = useState<ApiSchema<'AdminLLMProbeOut'> | null>(null)

  const providersQuery = useQuery({
    queryKey: queryKeys.llmProviders(),
    queryFn: ({ signal }) => fetchAdminLLMProviders(signal),
  })

  const refreshProviders = async () => {
    const res = await providersQuery.refetch()
    if (res.isError) {
      message.error(extractErrorMessage(res.error, '刷新渠道列表失败'))
      return
    }
    message.success('加密渠道列表已刷新')
  }

  const handleCopyText = async (value: string, label: string) => {
    const copied = await copyTextToClipboard(value)
    if (copied) {
      message.success(`已复制${label}`)
    } else {
      message.warning('当前环境不支持自动复制，请手动选择复制')
    }
  }

  const handleRotateAllKeys = () => {
    const openConfirmDialog = modal.confirm
    openConfirmDialog({
      title: '确认执行全站渠道密钥零停机轮换？',
      content:
        '将使用当前 MultiFernet 首密钥重新加密全站所有已配置 API Key 的模型渠道，期间业务无中断并记录不可篡改审计日志。',
      okText: '立即轮换',
      cancelText: '取消',
      onOk: async () => {
        setRotatingKeys(true)
        try {
          const result = await rotateAdminLLMProviderKeys()
          message.success(
            `密钥轮换完成：扫描 ${formatInteger(result.total_providers)} 个渠道，成功重加密 ${formatInteger(result.rotated_count)} 个，跳过 ${formatInteger(result.skipped_count)} 个`,
          )
          void queryClient.invalidateQueries({ queryKey: queryKeys.llmProviders() })
        } catch (err) {
          message.error(extractErrorMessage(err, '全站密钥轮换失败'))
        } finally {
          setRotatingKeys(false)
        }
      },
    })
  }

  const handleProbeProvider = async (record: ApiSchema<'AdminLLMProviderOut'>) => {
    setProbingId(record.id)
    try {
      const result = await probeAdminLLMProvider(record.id)
      setLastProbe(result)
      const statusMeta = HEALTH_STATUS_META[result.health_status]
      const summary = `渠道「${result.provider_name}」探活结果：${statusMeta.label} · 耗时 ${formatInteger(result.latency_ms)} ms · ${result.detail}`
      if (result.health_status === 'healthy') {
        message.success(summary)
      } else {
        message.warning(summary)
      }
      void queryClient.invalidateQueries({ queryKey: queryKeys.llmProviders() })
    } catch (err) {
      message.error(extractErrorMessage(err, `渠道「${record.name}」连通性探活失败`))
    } finally {
      setProbingId(null)
    }
  }

  const handleDeleteProvider = (record: ApiSchema<'AdminLLMProviderOut'>) => {
    const openConfirmDialog = modal.confirm
    openConfirmDialog({
      title: `确认删除加密渠道「${record.name}」？`,
      content: `删除后将同步移除该渠道及其挂载的 ${formatInteger(record.model_count ?? 0)} 个规范化模型配置，操作将写入审计日志且不可恢复。`,
      okText: '确认删除',
      cancelText: '取消',
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await deleteAdminLLMProvider(record.id)
          message.success(`渠道「${record.name}」已删除`)
          void queryClient.invalidateQueries({ queryKey: queryKeys.llmProviders() })
          void queryClient.invalidateQueries({ queryKey: queryKeys.llmModels() })
        } catch (err) {
          message.error(extractErrorMessage(err, '删除模型渠道失败'))
        }
      },
    })
  }

  const columns: ColumnsType<ApiSchema<'AdminLLMProviderOut'>> = [
    {
      title: '渠道名称',
      dataIndex: 'name',
      key: 'name',
      width: 210,
      render: (name: string, record) => (
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="truncate text-xs font-medium text-[var(--sa-text)]">{name}</span>
          <div className="flex items-center gap-1 text-[11px] text-[var(--sa-text-muted)]">
            <Tooltip title={record.id}>
              <span className="font-mono">{shortUuid(record.id)}</span>
            </Tooltip>
            <Button
              type="text"
              size="small"
              icon={<Copy className="h-3 w-3" aria-hidden="true" />}
              aria-label={`复制渠道 ID ${record.id}`}
              onClick={() => {
                void handleCopyText(record.id, '渠道 ID')
              }}
            />
          </div>
        </div>
      ),
    },
    {
      title: '协议类型',
      dataIndex: 'provider_type',
      key: 'provider_type',
      width: 112,
      render: (providerType: ApiSchema<'ProviderType'>) => {
        const meta = PROVIDER_TYPE_META[providerType]
        return <Tag color={meta.color}>{meta.label}</Tag>
      },
    },
    {
      title: '基础地址 (Base URL)',
      dataIndex: 'base_url',
      key: 'base_url',
      width: 260,
      render: (baseUrl: string, record) => (
        <div className="flex min-w-0 flex-col gap-1">
          <Tooltip title={baseUrl}>
            <span className="max-w-56 truncate font-mono text-xs text-[var(--sa-text-secondary)]">{baseUrl}</span>
          </Tooltip>
          {record.allow_local_ollama ? <Tag color="orange">受控本地 Ollama 白名单</Tag> : null}
        </div>
      ),
    },
    {
      title: '密钥脱敏掩码',
      dataIndex: 'api_key_masked',
      key: 'api_key_masked',
      width: 170,
      render: (masked: string | undefined, record) => (
        <span className="font-mono text-xs text-[var(--sa-text)]">
          {masked ? masked : record.has_api_key ? '已加密存储' : '未配置'}
        </span>
      ),
    },
    {
      title: '健康状态 / 上次探活',
      dataIndex: 'last_health_status',
      key: 'health',
      width: 184,
      render: (status: ApiSchema<'HealthStatus'>, record) => {
        const meta = HEALTH_STATUS_META[status]
        return (
          <div className="flex flex-col gap-0.5">
            <div>
              <Tag color={meta.color}>{meta.label}</Tag>
            </div>
            <span className="font-mono text-[11px] tabular-nums text-[var(--sa-text-muted)]">
              {formatDateTime(record.last_health_checked_at)}
            </span>
          </div>
        )
      },
    },
    {
      title: '优先级 / 超时',
      key: 'routing',
      width: 124,
      render: (_value: unknown, record) => (
        <span className="font-mono text-xs tabular-nums text-[var(--sa-text-secondary)]">
          #{record.priority} / {record.timeout_seconds}s
        </span>
      ),
    },
    {
      title: '挂载模型数',
      dataIndex: 'model_count',
      key: 'model_count',
      width: 104,
      align: 'right',
      render: (count: number | undefined) => (
        <span className="font-mono text-xs font-medium tabular-nums text-[var(--sa-text)]">
          {formatInteger(count ?? 0)}
        </span>
      ),
    },
    {
      title: '启停状态',
      dataIndex: 'is_active',
      key: 'is_active',
      width: 96,
      render: (isActive: boolean) => <Tag color={isActive ? 'green' : 'default'}>{isActive ? '启用中' : '已停用'}</Tag>,
    },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 196,
      render: (_value: unknown, record) => (
        <PermissionGuard
          code="admin:llm:write"
          fallback={<span className="text-xs text-[var(--sa-text-muted)]">—</span>}
        >
          <div className="flex items-center gap-1">
            <Button
              type="link"
              size="small"
              loading={probingId === record.id}
              icon={<Activity className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => {
                void handleProbeProvider(record)
              }}
            >
              探活
            </Button>
            <Button
              type="link"
              size="small"
              icon={<Pencil className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => {
                setEditingProvider(record)
                setFormOpen(true)
              }}
            >
              编辑
            </Button>
            <Button
              type="link"
              size="small"
              danger
              icon={<Trash2 className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => handleDeleteProvider(record)}
            >
              删除
            </Button>
          </div>
        </PermissionGuard>
      ),
    },
  ]

  const providersTabContent = (
    <div className="flex min-w-0 flex-col gap-4">
      {providersQuery.isError ? (
        <Alert
          type="error"
          showIcon
          message="加密上游渠道加载失败"
          description={extractErrorMessage(providersQuery.error, '请检查后端服务状态与 admin:llm:read 权限')}
        />
      ) : null}

      {lastProbe ? (
        <Alert
          type={lastProbe.health_status === 'healthy' ? 'success' : 'warning'}
          showIcon
          closable
          onClose={() => setLastProbe(null)}
          message={`最近探活 · ${lastProbe.provider_name}（${HEALTH_STATUS_META[lastProbe.health_status].label} · ${formatInteger(lastProbe.latency_ms)} ms）`}
          description={`${lastProbe.detail}${lastProbe.http_status ? ` · HTTP ${lastProbe.http_status}` : ''} · ${formatDateTime(lastProbe.checked_at)}`}
        />
      ) : null}

      <div className="sa-card flex min-w-0 flex-col gap-3 p-4">
        <Table<ApiSchema<'AdminLLMProviderOut'>>
          rowKey="id"
          size="middle"
          columns={columns}
          dataSource={providersQuery.data ?? []}
          loading={providersQuery.isPending || providersQuery.isFetching}
          scroll={{ x: 1460 }}
          pagination={{ pageSize: 20, showTotal: (total) => `共 ${formatInteger(total)} 个加密渠道` }}
        />
      </div>
    </div>
  )

  return (
    <div className="mx-auto flex w-full max-w-[1600px] min-w-0 flex-col gap-5">
      <div className="sa-card flex flex-wrap items-center justify-between gap-4 p-5">
        <div className="flex min-w-0 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <ServerCog className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
            <h2 className="m-0 text-base font-semibold text-[var(--sa-text)]">LLM 加密渠道与模型治理中心</h2>
            <Tag color="gold">MultiFernet 零回显 · SSRF 防护</Tag>
          </div>
          <p className="m-0 text-xs text-[var(--sa-text-muted)]">
            统一管理多协议加密上游渠道、规范化模型目录与真实上游单轮对话沙箱；API Key 永不明文回显，支持零停机批量轮换。
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Button
            loading={providersQuery.isFetching}
            icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => {
              void refreshProviders()
            }}
          >
            刷新渠道
          </Button>
          <PermissionGuard code="admin:llm:write">
            <Button
              loading={rotatingKeys}
              icon={<KeyRound className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={handleRotateAllKeys}
            >
              一键轮换全部密钥
            </Button>
            <Button
              type="primary"
              icon={<Plus className="h-4 w-4" aria-hidden="true" />}
              onClick={() => {
                setEditingProvider(null)
                setFormOpen(true)
              }}
            >
              新建加密渠道
            </Button>
          </PermissionGuard>
        </div>
      </div>

      <Tabs
        activeKey={activeTab}
        onChange={(key) => setActiveTab(key as 'providers' | 'models' | 'sandbox')}
        items={[
          { key: 'providers', label: '加密上游渠道', children: providersTabContent },
          {
            key: 'models',
            label: '规范化模型目录',
            children: <ModelCatalogTab providers={providersQuery.data ?? []} />,
          },
          { key: 'sandbox', label: '真实对话沙箱', children: <LLMSandboxTab /> },
        ]}
      />

      <ProviderFormModal
        open={formOpen}
        provider={editingProvider}
        onClose={() => {
          setFormOpen(false)
          setEditingProvider(null)
        }}
        onSuccess={() => {
          void queryClient.invalidateQueries({ queryKey: queryKeys.llmProviders() })
          void queryClient.invalidateQueries({ queryKey: queryKeys.llmModels() })
        }}
      />
    </div>
  )
}
