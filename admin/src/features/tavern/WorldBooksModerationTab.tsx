import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Alert, App, Button, Form, Input, Modal, Radio, Select, Table, Tag, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { BookOpenCheck, Copy, Eye, RefreshCw, Search } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { PermissionGuard } from '@/components/auth/PermissionGuard'
import { fetchAdminWorldBooks, updateAdminWorldBookVisibility } from '@/services/adminAiApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatDateTime, formatInteger, shortUuid } from '@/utils/format'

interface WorldBookFilterValues {
  keyword?: string
  is_public?: boolean
}

interface VisibilityFormValues {
  is_public: boolean
  reason: string
}

const VISIBILITY_FILTER_OPTIONS = [
  { value: true, label: '公开可见' },
  { value: false, label: '仅私有' },
]

/**
 * 全站单轨世界书合规风控分页检索标签页。
 * 展示世界书所有者、绑定角色、词条启用与向量化进度、Token 预算，并在写权限下支持带必填审计原因的可见性调整。
 */
export function WorldBooksModerationTab() {
  const { message } = App.useApp()
  const queryClient = useQueryClient()
  const [filterForm] = Form.useForm<WorldBookFilterValues>()
  const [visibilityForm] = Form.useForm<VisibilityFormValues>()

  const [appliedFilters, setAppliedFilters] = useState<WorldBookFilterValues>({})
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [targetBook, setTargetBook] = useState<ApiSchema<'AdminWorldBookItemOut'> | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const queryParams = useMemo(() => {
    const params: { page: number; page_size: number; keyword?: string; is_public?: boolean } = {
      page,
      page_size: pageSize,
    }
    const keyword = appliedFilters.keyword?.trim()
    if (keyword) params.keyword = keyword
    if (typeof appliedFilters.is_public === 'boolean') params.is_public = appliedFilters.is_public
    return params
  }, [appliedFilters, page, pageSize])

  const worldBooksQuery = useQuery({
    queryKey: queryKeys.worldbooks(queryParams),
    queryFn: ({ signal }) => fetchAdminWorldBooks(queryParams, signal),
  })

  const handleCopyId = async (id: string, label: string) => {
    const copied = await copyTextToClipboard(id)
    if (copied) {
      message.success(`已复制${label}`)
    } else {
      message.warning('当前环境不支持自动复制，请手动选择复制')
    }
  }

  useEffect(() => {
    if (!targetBook) return
    visibilityForm.setFieldsValue({
      is_public: !targetBook.is_public,
      reason: '',
    })
  }, [targetBook, visibilityForm])

  const handleOpenVisibilityModal = (record: ApiSchema<'AdminWorldBookItemOut'>) => {
    setTargetBook(record)
  }

  const handleCloseModal = () => {
    if (submitting) return
    setTargetBook(null)
  }

  const handleSubmitVisibility = async () => {
    if (!targetBook) return
    let values: VisibilityFormValues
    try {
      values = await visibilityForm.validateFields()
    } catch {
      return
    }

    setSubmitting(true)
    try {
      const payload: ApiSchema<'AdminWorldBookVisibilityRequest'> = {
        is_public: Boolean(values.is_public),
        reason: values.reason.trim(),
      }
      const updated = await updateAdminWorldBookVisibility(targetBook.id, payload)
      message.success(
        `世界书「${updated.name}」已${updated.is_public ? '设为公开可见' : '合规下架为私有'}（v${updated.version}）`,
      )
      setTargetBook(null)
      visibilityForm.resetFields()
      void queryClient.invalidateQueries({ queryKey: queryKeys.worldbooks() })
    } catch (err) {
      message.error(extractErrorMessage(err, '调整世界书公开可见性失败'))
    } finally {
      setSubmitting(false)
    }
  }

  const columns: ColumnsType<ApiSchema<'AdminWorldBookItemOut'>> = [
    {
      title: '世界书名称 / 版本',
      dataIndex: 'name',
      key: 'name',
      width: 240,
      render: (name: string, record) => (
        <div className="flex min-w-0 flex-col gap-0.5">
          <div className="flex items-center gap-1.5">
            <Tooltip title={name}>
              <span className="truncate text-xs font-medium text-[var(--sa-text)]">{name}</span>
            </Tooltip>
            <Tag className="font-mono">v{record.version}</Tag>
          </div>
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
              aria-label={`复制世界书 ID ${record.id}`}
              onClick={() => {
                void handleCopyId(record.id, '世界书 ID')
              }}
            />
          </div>
        </div>
      ),
    },
    {
      title: '所有者',
      dataIndex: 'owner_user_id',
      key: 'owner',
      width: 200,
      render: (_ownerId: string, record) => (
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="truncate text-xs font-medium text-[var(--sa-text)]">
            {record.owner_username || record.owner_email || shortUuid(record.owner_user_id)}
          </span>
          <Tooltip title={record.owner_user_id}>
            <span className="truncate font-mono text-[11px] text-[var(--sa-text-muted)]">
              {record.owner_username && record.owner_email ? `${record.owner_email} · ` : ''}
              {shortUuid(record.owner_user_id)}
            </span>
          </Tooltip>
        </div>
      ),
    },
    {
      title: '绑定角色',
      dataIndex: 'character_name',
      key: 'character',
      width: 170,
      render: (characterName: string | null | undefined, record) =>
        record.character_id ? (
          <div className="flex min-w-0 flex-col gap-0.5">
            <span className="truncate text-xs text-[var(--sa-text)]">
              {characterName || shortUuid(record.character_id)}
            </span>
            <span className="font-mono text-[11px] text-[var(--sa-text-muted)]">{shortUuid(record.character_id)}</span>
          </div>
        ) : (
          <Tag color="default">独立世界书</Tag>
        ),
    },
    {
      title: '词条 / 向量化统计',
      key: 'entries',
      width: 196,
      render: (_value: unknown, record) => {
        const total = record.entry_count ?? 0
        const enabled = record.enabled_entry_count ?? 0
        const embedded = record.embedded_entry_count ?? 0
        return (
          <div className="flex flex-col gap-0.5 font-mono text-xs tabular-nums">
            <span className="text-[var(--sa-text)]">
              启用 {formatInteger(enabled)} / 总计 {formatInteger(total)}
            </span>
            <span className="text-[11px] text-[var(--sa-text-muted)]">
              向量化 {formatInteger(embedded)} / {formatInteger(total)}
            </span>
          </div>
        )
      },
    },
    {
      title: 'Token 预算 / 扫描配置',
      key: 'budget',
      width: 196,
      render: (_value: unknown, record) => (
        <div className="flex flex-col gap-0.5 font-mono text-xs tabular-nums">
          <span className="text-[var(--sa-text)]">
            预算 {formatInteger(record.token_budget)} · 估算 {formatInteger(record.total_tokens ?? 0)}
          </span>
          <span className="text-[11px] text-[var(--sa-text-muted)]">
            回溯 {record.scan_depth} 轮 · {record.recursive_scan ? `递归 ${record.max_recursion_depth} 层` : '非递归'}
          </span>
        </div>
      ),
    },
    {
      title: '公开状态',
      dataIndex: 'is_public',
      key: 'is_public',
      width: 108,
      render: (isPublic: boolean) => (
        <Tag color={isPublic ? 'green' : 'orange'}>{isPublic ? '公开可见' : '仅私有'}</Tag>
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
      title: '风控操作',
      key: 'actions',
      fixed: 'right',
      width: 120,
      render: (_value: unknown, record) => (
        <PermissionGuard
          code="admin:tavern:write"
          fallback={<span className="text-xs text-[var(--sa-text-muted)]">—</span>}
        >
          <Button
            type="link"
            size="small"
            icon={<Eye className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => handleOpenVisibilityModal(record)}
          >
            调整可见性
          </Button>
        </PermissionGuard>
      ),
    },
  ]

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="sa-card p-4">
        <Form<WorldBookFilterValues>
          form={filterForm}
          layout="vertical"
          onFinish={(values) => {
            setPage(1)
            setAppliedFilters({
              keyword: values.keyword?.trim() || undefined,
              is_public: typeof values.is_public === 'boolean' ? values.is_public : undefined,
            })
          }}
          className="grid grid-cols-1 gap-3 md:grid-cols-3"
        >
          <Form.Item label="关键词检索" name="keyword" className="mb-0">
            <Input allowClear placeholder="按世界书名称或说明检索" />
          </Form.Item>
          <Form.Item label="公开可见性" name="is_public" className="mb-0">
            <Select allowClear placeholder="全部可见性状态" options={VISIBILITY_FILTER_OPTIONS} />
          </Form.Item>
          <div className="flex flex-wrap items-end gap-2">
            <Button type="primary" htmlType="submit" icon={<Search className="h-3.5 w-3.5" aria-hidden="true" />}>
              查询
            </Button>
            <Button
              onClick={() => {
                filterForm.resetFields()
                setPage(1)
                setAppliedFilters({})
              }}
            >
              重置
            </Button>
            <Button
              loading={worldBooksQuery.isFetching}
              icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => {
                void worldBooksQuery.refetch()
              }}
            >
              刷新
            </Button>
          </div>
        </Form>
      </div>

      <div className="sa-card flex min-w-0 flex-col gap-3 p-4">
        {worldBooksQuery.isError ? (
          <Alert
            type="error"
            showIcon
            message="全站单轨世界书清单加载失败"
            description={extractErrorMessage(worldBooksQuery.error, '请检查后端服务状态与 admin:tavern:read 权限')}
          />
        ) : null}

        <Table<ApiSchema<'AdminWorldBookItemOut'>>
          rowKey="id"
          size="middle"
          columns={columns}
          dataSource={worldBooksQuery.data?.items ?? []}
          loading={worldBooksQuery.isPending || worldBooksQuery.isFetching}
          scroll={{ x: 1420 }}
          pagination={{
            current: page,
            pageSize,
            total: worldBooksQuery.data?.total ?? 0,
            showSizeChanger: true,
            pageSizeOptions: ['20', '50', '100'],
            showTotal: (total) => `共 ${formatInteger(total)} 本单轨世界书`,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPageSize !== pageSize ? 1 : nextPage)
              setPageSize(nextPageSize)
            },
          }}
        />
      </div>

      <Modal
        open={targetBook !== null}
        title={
          <div className="flex items-center gap-2">
            <BookOpenCheck className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
            <span>调整世界书可见性{targetBook ? ` · ${targetBook.name}` : ''}</span>
          </div>
        }
        width={540}
        confirmLoading={submitting}
        okText="提交变更"
        cancelText="取消"
        maskClosable={!submitting}
        closable={!submitting}
        onCancel={handleCloseModal}
        onOk={() => {
          void handleSubmitVisibility()
        }}
        destroyOnHidden
      >
        {targetBook ? (
          <div className="flex flex-col gap-4 pt-2">
            <div className="flex items-center justify-between gap-2 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-3 py-2 text-xs">
              <span className="text-[var(--sa-text-muted)]">当前公开状态</span>
              <Tag color={targetBook.is_public ? 'green' : 'orange'}>
                {targetBook.is_public ? '公开可见' : '仅私有'}
              </Tag>
            </div>

            <Alert
              type="warning"
              showIcon
              message="调整公开可见性将递增世界书缓存版本号并永久记入后台不可篡改审计日志，请填写完整合规原因。"
            />

            <Form<VisibilityFormValues> form={visibilityForm} layout="vertical" disabled={submitting}>
              <Form.Item
                label="目标可见性状态"
                name="is_public"
                rules={[{ required: true, message: '请选择目标可见性状态' }]}
              >
                <Radio.Group optionType="button" buttonStyle="solid">
                  <Radio value={false}>合规下架为私有</Radio>
                  <Radio value={true}>允许公开可见</Radio>
                </Radio.Group>
              </Form.Item>

              <Form.Item
                label="合规审计原因（必填）"
                name="reason"
                rules={[
                  { required: true, message: '请填写调整世界书可见性的合规审计原因' },
                  {
                    validator(_, value: string | undefined) {
                      const cleaned = (value ?? '').trim()
                      if (cleaned.length < 2) {
                        return Promise.reject(new Error('审计原因至少 2 个有效字符'))
                      }
                      if (cleaned.length > 500) {
                        return Promise.reject(new Error('审计原因不能超过 500 个字符'))
                      }
                      return Promise.resolve()
                    },
                  },
                ]}
              >
                <Input.TextArea
                  rows={3}
                  maxLength={500}
                  showCount
                  placeholder="请填写违规词条说明、举报工单号或恢复公开的复核依据"
                />
              </Form.Item>
            </Form>
          </div>
        ) : null}
      </Modal>
    </div>
  )
}
