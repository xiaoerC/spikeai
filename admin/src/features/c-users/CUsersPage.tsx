import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Alert, App, Button, Form, Input, Modal, Select, Table, Tag, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { Ban, CheckCircle2, Copy, Eye, RefreshCw, Search, Users } from 'lucide-react'
import { useMemo, useState } from 'react'
import { PermissionGuard } from '@/components/auth/PermissionGuard'
import { fetchAdminCUsers, updateAdminCUserStatus } from '@/services/adminOpsApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatDateTime, formatInteger, shortUuid } from '@/utils/format'
import { CUserDetailDrawer } from './CUserDetailDrawer'

type CUserItem = ApiSchema<'AdminCUserItemOut'>
type CUserStatus = ApiSchema<'CUserStatus'>
type TargetToggleStatus = ApiSchema<'AdminCUserStatusUpdateRequest'>['status']

interface CUsersFilterValues {
  keyword?: string
  status?: CUserStatus
}

interface StatusToggleFormValues {
  reason: string
}

interface StatusModalTarget {
  user: CUserItem
  nextStatus: TargetToggleStatus
}

const USER_STATUS_META: Record<CUserStatus, { label: string; color: string }> = {
  active: { label: '正常', color: 'success' },
  disabled: { label: '已封禁', color: 'error' },
  deleted: { label: '已注销', color: 'default' },
}

const USER_STATUS_OPTIONS: Array<{ value: CUserStatus; label: string }> = [
  { value: 'active', label: '正常 (active)' },
  { value: 'disabled', label: '已封禁 (disabled)' },
  { value: 'deleted', label: '已注销 (deleted)' },
]

function buildCUsersQueryParams(filters: CUsersFilterValues, page: number, pageSize: number) {
  const params: { page: number; page_size: number; keyword?: string; status?: string } = {
    page,
    page_size: pageSize,
  }
  const keyword = filters.keyword?.trim()
  if (keyword) params.keyword = keyword
  if (filters.status) params.status = filters.status
  return params
}

/**
 * C 端用户治理与账号状态管控页面。
 * 支持多维分页检索、档案抽屉审计以及受 `admin:user:write` 权限保护的账号封禁与恢复。
 */
export function CUsersPage() {
  const { message } = App.useApp()
  const queryClient = useQueryClient()
  const [filterForm] = Form.useForm<CUsersFilterValues>()
  const [statusForm] = Form.useForm<StatusToggleFormValues>()

  const [appliedFilters, setAppliedFilters] = useState<CUsersFilterValues>({})
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [detailUserId, setDetailUserId] = useState<string | null>(null)
  const [statusTarget, setStatusTarget] = useState<StatusModalTarget | null>(null)

  const queryParams = useMemo(
    () => buildCUsersQueryParams(appliedFilters, page, pageSize),
    [appliedFilters, page, pageSize],
  )

  const usersQuery = useQuery({
    queryKey: queryKeys.cUsers(queryParams),
    queryFn: ({ signal }) => fetchAdminCUsers(queryParams, signal),
  })

  const statusMutation = useMutation({
    mutationFn: ({ userId, payload }: { userId: string; payload: ApiSchema<'AdminCUserStatusUpdateRequest'> }) =>
      updateAdminCUserStatus(userId, payload),
  })

  const handleCopyText = async (value: string, label: string) => {
    const copied = await copyTextToClipboard(value)
    if (copied) message.success(`已复制${label}`)
    else message.warning('当前环境不支持自动复制，请手动选择复制')
  }

  const handleFilterSubmit = (values: CUsersFilterValues) => {
    setPage(1)
    setAppliedFilters({ keyword: values.keyword?.trim() || undefined, status: values.status || undefined })
  }

  const handleFilterReset = () => {
    filterForm.resetFields()
    setPage(1)
    setAppliedFilters({})
  }

  const handleRefresh = async () => {
    const res = await usersQuery.refetch()
    if (res.isError) message.error(extractErrorMessage(res.error, '刷新 C 端用户列表失败'))
    else message.success('C 端用户列表已刷新')
  }

  const openStatusModal = (user: CUserItem, nextStatus: TargetToggleStatus) => {
    statusForm.resetFields()
    setStatusTarget({ user, nextStatus })
  }

  const closeStatusModal = () => {
    if (statusMutation.isPending) return
    statusForm.resetFields()
    setStatusTarget(null)
  }

  const handleStatusConfirm = async () => {
    if (!statusTarget) return
    let values: StatusToggleFormValues
    try {
      values = await statusForm.validateFields()
    } catch {
      return
    }

    const reason = values.reason.trim()
    try {
      const result = await statusMutation.mutateAsync({
        userId: statusTarget.user.id,
        payload: { status: statusTarget.nextStatus, reason },
      })
      const actionText = result.status === 'disabled' ? '已封禁账号' : '已恢复启用账号'
      const revokeHint = result.sessions_revoked ? `，令牌版本升至 v${result.token_version} 并已踢下线全部终端` : ''
      message.success(`${actionText}${revokeHint}`)
      statusForm.resetFields()
      setStatusTarget(null)
      void queryClient.invalidateQueries({ queryKey: queryKeys.cUsers() })
      void queryClient.invalidateQueries({ queryKey: queryKeys.cUserDetail(result.id) })
    } catch (err) {
      message.error(extractErrorMessage(err, '更新 C 端用户状态失败，请核对权限后重试'))
    }
  }

  const columns: ColumnsType<CUserItem> = [
    {
      title: '用户身份',
      dataIndex: 'email',
      key: 'identity',
      width: 256,
      render: (_email: string, record) => (
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="truncate text-xs font-medium text-[var(--sa-text)]">{record.username || record.email}</span>
          {record.username ? (
            <span className="truncate text-[11px] text-[var(--sa-text-secondary)]">{record.email}</span>
          ) : null}
          <div className="flex items-center gap-1 text-[11px] text-[var(--sa-text-muted)]">
            <Tooltip title={record.id}>
              <span className="font-mono">{shortUuid(record.id)}</span>
            </Tooltip>
            <Button
              type="text"
              size="small"
              icon={<Copy className="h-3 w-3" aria-hidden="true" />}
              aria-label={`复制用户 UUID ${record.id}`}
              onClick={() => {
                void handleCopyText(record.id, '用户 UUID')
              }}
            />
          </div>
        </div>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 96,
      render: (status: CUserStatus) => {
        const meta = USER_STATUS_META[status]
        return <Tag color={meta.color}>{meta.label}</Tag>
      },
    },
    {
      title: '星元余额',
      dataIndex: 'star_coins',
      key: 'star_coins',
      width: 120,
      align: 'right',
      render: (coins: number) => (
        <span className="font-mono text-xs font-medium tabular-nums text-[var(--sa-text)]">{formatInteger(coins)}</span>
      ),
    },
    {
      title: '月华余额',
      dataIndex: 'moon_gems',
      key: 'moon_gems',
      width: 120,
      align: 'right',
      render: (gems: number) => (
        <span className="font-mono text-xs font-medium tabular-nums text-[var(--sa-accent)]">
          {formatInteger(gems)}
        </span>
      ),
    },
    {
      title: '等级快照',
      key: 'levels',
      width: 210,
      render: (_value: unknown, record) => (
        <div className="flex flex-wrap items-center gap-1 tabular-nums">
          <Tag color={record.vip_level > 0 ? 'gold' : 'default'}>VIP {record.vip_level}</Tag>
          <Tag color="blue">玩家 Lv.{record.player_level}</Tag>
          <Tag color="purple">创作者 Lv.{record.creator_level}</Tag>
        </div>
      ),
    },
    {
      title: '令牌版本',
      dataIndex: 'token_version',
      key: 'token_version',
      width: 96,
      align: 'right',
      render: (version: number) => (
        <span className="font-mono text-xs tabular-nums text-[var(--sa-text-secondary)]">v{version}</span>
      ),
    },
    {
      title: '注册时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 168,
      render: (createdAt: string) => (
        <span className="font-mono text-xs tabular-nums text-[var(--sa-text-secondary)]">
          {formatDateTime(createdAt)}
        </span>
      ),
    },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 168,
      render: (_value: unknown, record) => (
        <div className="flex items-center gap-1">
          <Button
            type="link"
            size="small"
            icon={<Eye className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => setDetailUserId(record.id)}
          >
            查看档案
          </Button>
          <PermissionGuard code="admin:user:write">
            {record.status === 'active' ? (
              <Button
                type="link"
                size="small"
                danger
                icon={<Ban className="h-3.5 w-3.5" aria-hidden="true" />}
                onClick={() => openStatusModal(record, 'disabled')}
              >
                封禁
              </Button>
            ) : record.status === 'disabled' ? (
              <Button
                type="link"
                size="small"
                icon={<CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />}
                onClick={() => openStatusModal(record, 'active')}
              >
                启用
              </Button>
            ) : null}
          </PermissionGuard>
        </div>
      ),
    },
  ]

  const isBanAction = statusTarget?.nextStatus === 'disabled'

  return (
    <div className="mx-auto flex w-full max-w-[1600px] min-w-0 flex-col gap-5">
      <div className="sa-card flex flex-wrap items-center justify-between gap-4 p-5">
        <div className="flex min-w-0 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <Users className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
            <h2 className="m-0 text-base font-semibold text-[var(--sa-text)]">C 端用户治理中心</h2>
            <Tag color="blue">全端会话管控</Tag>
          </div>
          <p className="m-0 text-xs text-[var(--sa-text-muted)]">
            检索 C 端用户档案、资产与等级状态；执行账号封禁将自动递增 token_version 并立刻吊销全端在线会话。
          </p>
        </div>
        <Button
          loading={usersQuery.isFetching}
          icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
          onClick={() => {
            void handleRefresh()
          }}
        >
          刷新
        </Button>
      </div>

      <div className="sa-card p-4">
        <Form<CUsersFilterValues>
          form={filterForm}
          layout="vertical"
          onFinish={handleFilterSubmit}
          className="grid grid-cols-1 gap-3 md:grid-cols-3"
        >
          <Form.Item label="关键词" name="keyword" className="mb-0">
            <Input allowClear placeholder="按昵称、注册邮箱或邀请码检索" />
          </Form.Item>
          <Form.Item label="账号状态" name="status" className="mb-0">
            <Select allowClear placeholder="全部账号状态" options={USER_STATUS_OPTIONS} />
          </Form.Item>
          <div className="flex items-end gap-2">
            <Button type="primary" htmlType="submit" icon={<Search className="h-3.5 w-3.5" aria-hidden="true" />}>
              查询
            </Button>
            <Button onClick={handleFilterReset}>重置</Button>
          </div>
        </Form>
      </div>

      <div className="sa-card flex min-w-0 flex-col gap-3 p-4">
        {usersQuery.isError ? (
          <Alert
            type="error"
            showIcon
            message="C 端用户列表加载失败"
            description={extractErrorMessage(usersQuery.error, '请检查管理后台服务状态与用户查询权限')}
          />
        ) : null}

        <Table<CUserItem>
          rowKey="id"
          size="middle"
          columns={columns}
          dataSource={usersQuery.data?.items ?? []}
          loading={usersQuery.isPending || usersQuery.isFetching}
          scroll={{ x: 1260 }}
          pagination={{
            current: page,
            pageSize,
            total: usersQuery.data?.total ?? 0,
            showSizeChanger: true,
            pageSizeOptions: ['20', '50', '100'],
            showTotal: (total) => `共 ${formatInteger(total)} 名 C 端用户`,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPageSize !== pageSize ? 1 : nextPage)
              setPageSize(nextPageSize)
            },
          }}
        />
      </div>

      <CUserDetailDrawer userId={detailUserId} onClose={() => setDetailUserId(null)} />

      <Modal
        open={statusTarget !== null}
        title={isBanAction ? '确认封禁 C 端用户账号' : '确认恢复启用 C 端用户账号'}
        width={520}
        confirmLoading={statusMutation.isPending}
        okText={isBanAction ? '确认封禁并踢下线' : '确认恢复启用'}
        cancelText="取消"
        okButtonProps={{ danger: isBanAction }}
        maskClosable={!statusMutation.isPending}
        closable={!statusMutation.isPending}
        onCancel={closeStatusModal}
        onOk={() => {
          void handleStatusConfirm()
        }}
        destroyOnHidden
      >
        {statusTarget ? (
          <div className="flex flex-col gap-4 pt-2">
            <Alert
              type={isBanAction ? 'warning' : 'info'}
              showIcon
              message={
                isBanAction
                  ? '封禁操作将递增该用户的 token_version 并立刻踢下线其全部已登录终端，操作事由将永久写入不可篡改审计日志。'
                  : '启用操作将恢复该账号的正常登录与平台使用权限，操作事由将写入不可篡改审计日志。'
              }
            />

            <div className="flex flex-col gap-1.5 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-3 py-2.5 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[var(--sa-text-muted)]">目标用户</span>
                <span className="font-medium text-[var(--sa-text)]">
                  {statusTarget.user.username || statusTarget.user.email}
                </span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-[var(--sa-text-muted)]">注册邮箱</span>
                <span className="font-mono text-[var(--sa-text-secondary)]">{statusTarget.user.email}</span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-[var(--sa-text-muted)]">当前令牌版本</span>
                <span className="font-mono tabular-nums text-[var(--sa-text)]">v{statusTarget.user.token_version}</span>
              </div>
            </div>

            <Form<StatusToggleFormValues> form={statusForm} layout="vertical" disabled={statusMutation.isPending}>
              <Form.Item
                label="运营操作原因"
                name="reason"
                rules={[
                  { required: true, message: '请填写账号状态变更原因' },
                  {
                    validator(_, value: string | undefined) {
                      const len = (value ?? '').trim().length
                      if (len < 2) return Promise.reject(new Error('操作原因至少 2 个有效字符'))
                      if (len > 500) return Promise.reject(new Error('操作原因不能超过 500 个字符'))
                      return Promise.resolve()
                    },
                  },
                ]}
              >
                <Input.TextArea
                  rows={3}
                  maxLength={500}
                  showCount
                  placeholder={
                    isBanAction
                      ? '请填写封禁依据、违规工单号或风控结论（必填）'
                      : '请填写解除封禁说明或申诉复核结论（必填）'
                  }
                />
              </Form.Item>
            </Form>
          </div>
        ) : null}
      </Modal>
    </div>
  )
}
