import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Alert, App, Button, Table, Tabs, Tag, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { Copy, Library, Pencil, Plus, RefreshCw, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { PermissionGuard } from '@/components/auth/PermissionGuard'
import { deleteAdminTavernPreset, fetchAdminTavernPresets } from '@/services/adminAiApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatDateTime, formatInteger, shortUuid } from '@/utils/format'
import { PresetFormModal } from './PresetFormModal'
import { RegexSandboxTab } from './RegexSandboxTab'
import { WorldBooksModerationTab } from './WorldBooksModerationTab'

function formatSamplingBrief(params: Record<string, unknown> | undefined): string {
  if (!params) return '默认采样参数'
  const parts: string[] = []
  if (typeof params.temperature === 'number') parts.push(`T=${params.temperature}`)
  if (typeof params.top_p === 'number') parts.push(`P=${params.top_p}`)
  if (typeof params.max_tokens === 'number') parts.push(`Max=${params.max_tokens}`)
  return parts.length > 0 ? parts.join(' · ') : '默认采样参数'
}

/**
 * 酒馆系统预设、0.2s 防 ReDoS 正则安全沙箱与全站单轨世界书风控中心。
 */
export function TavernOpsPage() {
  const { message, modal } = App.useApp()
  const queryClient = useQueryClient()

  const [activeTab, setActiveTab] = useState<'presets' | 'regex' | 'worldbooks'>('presets')
  const [formOpen, setFormOpen] = useState(false)
  const [editingPreset, setEditingPreset] = useState<ApiSchema<'AdminTavernPresetOut'> | null>(null)

  const presetsQuery = useQuery({
    queryKey: queryKeys.tavernPresets(),
    queryFn: ({ signal }) => fetchAdminTavernPresets(signal),
  })

  const handleRefreshPresets = async () => {
    const res = await presetsQuery.refetch()
    if (res.isError) {
      message.error(extractErrorMessage(res.error, '刷新系统酒馆预设失败'))
      return
    }
    message.success('系统酒馆预设列表已刷新')
  }

  const handleCopyId = async (presetId: string) => {
    const copied = await copyTextToClipboard(presetId)
    if (copied) {
      message.success('已复制预设 ID')
    } else {
      message.warning('当前环境不支持自动复制，请手动选择复制')
    }
  }

  const handleDeletePreset = (record: ApiSchema<'AdminTavernPresetOut'>) => {
    const openConfirmDialog = modal.confirm
    openConfirmDialog({
      title: `确认删除系统酒馆预设「${record.name}」？`,
      content: `预设版本 v${record.version} 将被删除并记录不可篡改审计日志，此操作不可撤销。`,
      okText: '确认删除',
      cancelText: '取消',
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await deleteAdminTavernPreset(record.id)
          message.success(`系统预设「${record.name}」已删除`)
          void queryClient.invalidateQueries({ queryKey: queryKeys.tavernPresets() })
        } catch (err) {
          message.error(extractErrorMessage(err, '删除系统酒馆预设失败'))
        }
      },
    })
  }

  const columns: ColumnsType<ApiSchema<'AdminTavernPresetOut'>> = [
    {
      title: '预设名称 / 说明',
      dataIndex: 'name',
      key: 'name',
      width: 260,
      render: (name: string, record) => (
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="truncate text-xs font-medium text-[var(--sa-text)]">{name}</span>
          {record.description ? (
            <Tooltip title={record.description}>
              <span className="truncate text-[11px] text-[var(--sa-text-muted)]">{record.description}</span>
            </Tooltip>
          ) : null}
          <div className="flex items-center gap-1 text-[11px] text-[var(--sa-text-muted)]">
            <Tooltip title={record.id}>
              <span className="font-mono">{shortUuid(record.id)}</span>
            </Tooltip>
            <Button
              type="text"
              size="small"
              icon={<Copy className="h-3 w-3" aria-hidden="true" />}
              aria-label={`复制预设 ID ${record.id}`}
              onClick={() => {
                void handleCopyId(record.id)
              }}
            />
          </div>
        </div>
      ),
    },
    {
      title: '版本',
      dataIndex: 'version',
      key: 'version',
      width: 92,
      render: (version: number) => <Tag className="font-mono">v{version}</Tag>,
    },
    {
      title: '默认 / 启用态',
      key: 'status',
      width: 164,
      render: (_value: unknown, record) => (
        <div className="flex flex-wrap items-center gap-1">
          {record.is_default ? <Tag color="gold">系统默认</Tag> : <Tag color="default">常规预设</Tag>}
          <Tag color={record.is_active ? 'green' : 'default'}>{record.is_active ? '启用中' : '已停用'}</Tag>
        </div>
      ),
    },
    {
      title: '条目数统计',
      key: 'counts',
      width: 210,
      render: (_value: unknown, record) => (
        <div className="flex flex-wrap items-center gap-1.5 font-mono text-xs tabular-nums text-[var(--sa-text-secondary)]">
          <span>槽位 {formatInteger(record.prompts_json?.length ?? 0)}</span>
          <span>·</span>
          <span>排序 {formatInteger(record.prompt_order_json?.length ?? 0)}</span>
          <span>·</span>
          <span>正则 {formatInteger(record.regex_scripts_json?.length ?? 0)}</span>
        </div>
      ),
    },
    {
      title: '采样参数摘要',
      dataIndex: 'sampling_params_json',
      key: 'sampling',
      width: 190,
      render: (params: Record<string, unknown> | undefined) => (
        <span className="font-mono text-xs tabular-nums text-[var(--sa-text-muted)]">
          {formatSamplingBrief(params)}
        </span>
      ),
    },
    {
      title: '更新时间',
      dataIndex: 'updated_at',
      key: 'updated_at',
      width: 164,
      render: (updatedAt: string) => (
        <span className="font-mono text-xs tabular-nums text-[var(--sa-text-secondary)]">
          {formatDateTime(updatedAt)}
        </span>
      ),
    },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 136,
      render: (_value: unknown, record) => (
        <PermissionGuard
          code="admin:tavern:write"
          fallback={<span className="text-xs text-[var(--sa-text-muted)]">—</span>}
        >
          <div className="flex items-center gap-1">
            <Button
              type="link"
              size="small"
              icon={<Pencil className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => {
                setEditingPreset(record)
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
              onClick={() => handleDeletePreset(record)}
            >
              删除
            </Button>
          </div>
        </PermissionGuard>
      ),
    },
  ]

  const presetsTabContent = (
    <div className="flex min-w-0 flex-col gap-4">
      {presetsQuery.isError ? (
        <Alert
          type="error"
          showIcon
          message="系统酒馆预设列表加载失败"
          description={extractErrorMessage(presetsQuery.error, '请检查后端服务状态与 admin:tavern:read 权限')}
        />
      ) : null}

      <div className="sa-card flex min-w-0 flex-col gap-3 p-4">
        <Table<ApiSchema<'AdminTavernPresetOut'>>
          rowKey="id"
          size="middle"
          columns={columns}
          dataSource={presetsQuery.data ?? []}
          loading={presetsQuery.isPending || presetsQuery.isFetching}
          scroll={{ x: 1240 }}
          pagination={{ pageSize: 20, showTotal: (total) => `共 ${formatInteger(total)} 套系统酒馆预设` }}
        />
      </div>
    </div>
  )

  return (
    <div className="mx-auto flex w-full max-w-[1600px] min-w-0 flex-col gap-5">
      <div className="sa-card flex flex-wrap items-center justify-between gap-4 p-5">
        <div className="flex min-w-0 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <Library className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
            <h2 className="m-0 text-base font-semibold text-[var(--sa-text)]">酒馆预设与世界书风控中心</h2>
            <Tag color="gold">0.2s 防 ReDoS · 单轨世界书</Tag>
          </div>
          <p className="m-0 text-xs text-[var(--sa-text-muted)]">
            维护系统级酒馆提示词与正则预设版本、在 0.2s
            超时熔断沙箱中校验回溯风险，并对全站单轨世界书实施合规可见性治理。
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Button
            loading={presetsQuery.isFetching}
            icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => {
              void handleRefreshPresets()
            }}
          >
            刷新预设
          </Button>
          <PermissionGuard code="admin:tavern:write">
            <Button
              type="primary"
              icon={<Plus className="h-4 w-4" aria-hidden="true" />}
              onClick={() => {
                setEditingPreset(null)
                setFormOpen(true)
              }}
            >
              新建系统预设
            </Button>
          </PermissionGuard>
        </div>
      </div>

      <Tabs
        activeKey={activeTab}
        onChange={(key) => setActiveTab(key as 'presets' | 'regex' | 'worldbooks')}
        items={[
          { key: 'presets', label: '系统酒馆预设', children: presetsTabContent },
          { key: 'regex', label: '0.2s 正则安全沙箱', children: <RegexSandboxTab /> },
          { key: 'worldbooks', label: '全站世界书风控', children: <WorldBooksModerationTab /> },
        ]}
      />

      <PresetFormModal
        open={formOpen}
        preset={editingPreset}
        onClose={() => {
          setFormOpen(false)
          setEditingPreset(null)
        }}
        onSuccess={() => {
          void queryClient.invalidateQueries({ queryKey: queryKeys.tavernPresets() })
        }}
      />
    </div>
  )
}
