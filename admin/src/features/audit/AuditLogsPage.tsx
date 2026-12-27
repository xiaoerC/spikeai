import { useQuery } from '@tanstack/react-query'
import { Alert, App, Button, Form, Input, Select, Table, Tag, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { Copy, Eye, RefreshCw, Search, ShieldCheck } from 'lucide-react'
import { useMemo, useState } from 'react'
import { fetchAdminAuditLogs } from '@/services/adminOpsApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatDateTime, formatInteger, shortUuid } from '@/utils/format'
import { AUDIT_ACTOR_TYPE_META, AUDIT_STATUS_META, AuditDetailDrawer } from './AuditDetailDrawer'

interface AuditFilterValues {
  actor_type?: 'client' | 'admin' | 'system'
  actor_name?: string
  action?: string
  resource_type?: string
  status?: 'success' | 'denied' | 'failed'
  request_id?: string
}

const ACTOR_TYPE_OPTIONS: Array<{ value: 'client' | 'admin' | 'system'; label: string }> = [
  { value: 'admin', label: AUDIT_ACTOR_TYPE_META.admin.label },
  { value: 'client', label: AUDIT_ACTOR_TYPE_META.client.label },
  { value: 'system', label: AUDIT_ACTOR_TYPE_META.system.label },
]

const STATUS_OPTIONS: Array<{ value: 'success' | 'denied' | 'failed'; label: string }> = [
  { value: 'success', label: AUDIT_STATUS_META.success.label },
  { value: 'denied', label: AUDIT_STATUS_META.denied.label },
  { value: 'failed', label: AUDIT_STATUS_META.failed.label },
]

function buildAuditQueryParams(filters: AuditFilterValues, page: number, pageSize: number) {
  const params: {
    page: number
    page_size: number
    actor_type?: 'client' | 'admin' | 'system'
    actor_name?: string
    action?: string
    resource_type?: string
    status?: 'success' | 'denied' | 'failed'
    request_id?: string
  } = {
    page,
    page_size: pageSize,
  }

  const actorName = filters.actor_name?.trim()
  const action = filters.action?.trim()
  const resourceType = filters.resource_type?.trim()
  const requestId = filters.request_id?.trim()

  if (filters.actor_type) params.actor_type = filters.actor_type
  if (actorName) params.actor_name = actorName
  if (action) params.action = action
  if (resourceType) params.resource_type = resourceType
  if (filters.status) params.status = filters.status
  if (requestId) params.request_id = requestId

  return params
}

/**
 * 不可篡改安全审计日志只读检索台。
 * 提供多维服务端筛选、分页浏览与只读详情抽屉核验，不暴露任何编辑、删除或清空操作入口。
 */
export function AuditLogsPage() {
  const { message } = App.useApp()
  const [filterForm] = Form.useForm<AuditFilterValues>()

  const [appliedFilters, setAppliedFilters] = useState<AuditFilterValues>({})
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [selectedRecord, setSelectedRecord] = useState<ApiSchema<'AuditLogOut'> | null>(null)

  const queryParams = useMemo(
    () => buildAuditQueryParams(appliedFilters, page, pageSize),
    [appliedFilters, page, pageSize],
  )

  const auditQuery = useQuery({
    queryKey: queryKeys.auditLogs(queryParams),
    queryFn: ({ signal }) => fetchAdminAuditLogs(queryParams, signal),
  })

  const handleCopyText = async (value: string, label: string) => {
    const copied = await copyTextToClipboard(value)
    if (copied) {
      message.success(`已复制${label}`)
    } else {
      message.warning('当前环境不支持自动复制，请手动选择复制')
    }
  }

  const handleFilterSubmit = (values: AuditFilterValues) => {
    setPage(1)
    setAppliedFilters({
      actor_type: values.actor_type || undefined,
      actor_name: values.actor_name?.trim() || undefined,
      action: values.action?.trim() || undefined,
      resource_type: values.resource_type?.trim() || undefined,
      status: values.status || undefined,
      request_id: values.request_id?.trim() || undefined,
    })
  }

  const handleFilterReset = () => {
    filterForm.resetFields()
    setPage(1)
    setAppliedFilters({})
  }

  const handleRefresh = async () => {
    const res = await auditQuery.refetch()
    if (res.isError) {
      message.error(extractErrorMessage(res.error, '刷新安全审计日志失败'))
      return
    }
    message.success('安全审计日志已刷新')
  }

  const columns: ColumnsType<ApiSchema<'AuditLogOut'>> = [
    {
      title: '记录时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 172,
      render: (createdAt: string) => (
        <span className="font-mono text-xs tabular-nums text-[var(--sa-text-secondary)]">
          {formatDateTime(createdAt)}
        </span>
      ),
    },
    {
      title: '操作主体',
      dataIndex: 'actor_type',
      key: 'actor',
      width: 210,
      render: (actorType: ApiSchema<'AuditLogOut'>['actor_type'], record) => {
        const meta = AUDIT_ACTOR_TYPE_META[actorType]
        const displayName = record.actor_name || (record.actor_id ? shortUuid(record.actor_id) : '—')
        return (
          <div className="flex min-w-0 flex-col gap-1">
            <div className="flex min-w-0 items-center gap-1.5">
              <Tag color={meta.color}>{meta.shortLabel}</Tag>
              <Tooltip title={record.actor_name || record.actor_id || undefined}>
                <span className="truncate text-xs font-medium text-[var(--sa-text)]">{displayName}</span>
              </Tooltip>
            </div>
            {record.actor_id ? (
              <Tooltip title={record.actor_id}>
                <span className="truncate font-mono text-[11px] text-[var(--sa-text-muted)]">
                  {shortUuid(record.actor_id)}
                </span>
              </Tooltip>
            ) : null}
          </div>
        )
      },
    },
    {
      title: '动作码',
      dataIndex: 'action',
      key: 'action',
      width: 210,
      render: (action: string) => (
        <Tooltip title={action}>
          <span className="block max-w-48 truncate font-mono text-xs font-medium text-[var(--sa-text)]">{action}</span>
        </Tooltip>
      ),
    },
    {
      title: '目标资源',
      dataIndex: 'resource_type',
      key: 'resource',
      width: 196,
      render: (resourceType: string | undefined, record) => {
        if (!resourceType && !record.resource_id) {
          return <span className="text-xs text-[var(--sa-text-muted)]">—</span>
        }
        return (
          <div className="flex min-w-0 flex-col gap-0.5">
            <span className="truncate font-mono text-xs text-[var(--sa-text)]">{resourceType || '—'}</span>
            {record.resource_id ? (
              <Tooltip title={record.resource_id}>
                <span className="truncate font-mono text-[11px] text-[var(--sa-text-muted)]">
                  {shortUuid(record.resource_id)}
                </span>
              </Tooltip>
            ) : null}
          </div>
        )
      },
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 96,
      render: (status: ApiSchema<'AuditLogOut'>['status']) => {
        const meta = AUDIT_STATUS_META[status]
        return <Tag color={meta.color}>{meta.shortLabel}</Tag>
      },
    },
    {
      title: '来源 IP',
      dataIndex: 'ip_address',
      key: 'ip_address',
      width: 144,
      render: (ipAddress: string | undefined) => (
        <span className="font-mono text-xs tabular-nums text-[var(--sa-text-secondary)]">{ipAddress || '—'}</span>
      ),
    },
    {
      title: '请求 ID',
      dataIndex: 'request_id',
      key: 'request_id',
      width: 196,
      render: (requestId: string | undefined) => {
        if (!requestId) {
          return <span className="text-xs text-[var(--sa-text-muted)]">—</span>
        }
        return (
          <div className="flex min-w-0 items-center gap-1">
            <Tooltip title={requestId}>
              <span className="max-w-36 truncate font-mono text-xs text-[var(--sa-text-secondary)]">{requestId}</span>
            </Tooltip>
            <Button
              type="text"
              size="small"
              icon={<Copy className="h-3 w-3" aria-hidden="true" />}
              aria-label={`复制请求 ID ${requestId}`}
              onClick={() => {
                void handleCopyText(requestId, '请求 ID')
              }}
            />
          </div>
        )
      },
    },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 112,
      render: (_value: unknown, record) => (
        <Button
          type="link"
          size="small"
          icon={<Eye className="h-3.5 w-3.5" aria-hidden="true" />}
          onClick={() => setSelectedRecord(record)}
        >
          查看详情
        </Button>
      ),
    },
  ]

  return (
    <div className="mx-auto flex w-full max-w-[1600px] min-w-0 flex-col gap-5">
      <div className="sa-card flex flex-wrap items-center justify-between gap-4 p-5">
        <div className="flex min-w-0 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
            <h2 className="m-0 text-base font-semibold text-[var(--sa-text)]">安全审计日志检索台</h2>
            <Tag color="gold">只读不可篡改</Tag>
          </div>
          <p className="m-0 text-xs text-[var(--sa-text-muted)]">
            不可篡改安全审计日志 · 仅支持只读检索（数据库层已收回运行时账号修改与删除权限）
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <Button
            loading={auditQuery.isFetching}
            icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => {
              void handleRefresh()
            }}
          >
            刷新
          </Button>
        </div>
      </div>

      <div className="sa-card p-4">
        <Form<AuditFilterValues>
          form={filterForm}
          layout="vertical"
          onFinish={handleFilterSubmit}
          className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4"
        >
          <Form.Item label="主体类型" name="actor_type" className="mb-0">
            <Select allowClear placeholder="全部主体类型" options={ACTOR_TYPE_OPTIONS} />
          </Form.Item>
          <Form.Item label="主体名称" name="actor_name" className="mb-0">
            <Input allowClear placeholder="按操作主体名称检索" />
          </Form.Item>
          <Form.Item label="动作码" name="action" className="mb-0">
            <Input allowClear className="font-mono" placeholder="例如 admin.finance.adjust" />
          </Form.Item>
          <Form.Item label="目标资源" name="resource_type" className="mb-0">
            <Input allowClear className="font-mono" placeholder="例如 wallet_transaction" />
          </Form.Item>
          <Form.Item label="执行状态" name="status" className="mb-0">
            <Select allowClear placeholder="全部执行状态" options={STATUS_OPTIONS} />
          </Form.Item>
          <Form.Item label="请求 ID (request_id)" name="request_id" className="mb-0">
            <Input allowClear className="font-mono" placeholder="按 X-Request-ID 检索" />
          </Form.Item>
          <div className="flex items-end gap-2 xl:col-span-2">
            <Button type="primary" htmlType="submit" icon={<Search className="h-3.5 w-3.5" aria-hidden="true" />}>
              查询
            </Button>
            <Button onClick={handleFilterReset}>重置</Button>
          </div>
        </Form>
      </div>

      <div className="sa-card flex min-w-0 flex-col gap-3 p-4">
        {auditQuery.isError ? (
          <Alert
            type="error"
            showIcon
            message="安全审计日志加载失败"
            description={extractErrorMessage(auditQuery.error, '请检查管理后台服务状态与审计只读权限')}
          />
        ) : null}

        <Table<ApiSchema<'AuditLogOut'>>
          rowKey="id"
          size="middle"
          columns={columns}
          dataSource={auditQuery.data?.items ?? []}
          loading={auditQuery.isPending || auditQuery.isFetching}
          scroll={{ x: 1380 }}
          pagination={{
            current: page,
            pageSize,
            total: auditQuery.data?.total ?? 0,
            showSizeChanger: true,
            pageSizeOptions: ['20', '50', '100'],
            showTotal: (total) => `共 ${formatInteger(total)} 条不可篡改日志`,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPageSize !== pageSize ? 1 : nextPage)
              setPageSize(nextPageSize)
            },
          }}
        />
      </div>

      <AuditDetailDrawer record={selectedRecord} onClose={() => setSelectedRecord(null)} />
    </div>
  )
}
