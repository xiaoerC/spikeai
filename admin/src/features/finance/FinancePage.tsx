import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Alert, App, Button, Form, Input, Select, Table, Tag, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { Copy, PlusCircle, RefreshCw, RotateCcw, Search, Wallet } from 'lucide-react'
import { useMemo, useState } from 'react'
import { PermissionGuard } from '@/components/auth/PermissionGuard'
import { fetchAdminFinanceTransactions } from '@/services/adminOpsApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatDateTime, formatInteger, shortUuid } from '@/utils/format'
import { TransactionRefundModal } from './TransactionRefundModal'
import { WalletAdjustModal } from './WalletAdjustModal'

interface FinanceFilterValues {
  user_id?: string
  tx_type?: string
  currency?: 'star' | 'moon'
  idempotency_key?: string
}

interface TxTypeBadgeMeta {
  label: string
  color: string
}

const TX_TYPE_META_MAP: Record<string, TxTypeBadgeMeta> = {
  admin_adjust: { label: '人工调账', color: 'gold' },
  admin_refund: { label: '反向冲正', color: 'magenta' },
  chat_freeze: { label: '对话扣费', color: 'blue' },
  chat_refund: { label: '对话退差', color: 'cyan' },
  daily_checkin: { label: '每日签到', color: 'green' },
  register_bonus: { label: '注册赠礼', color: 'lime' },
  invite_reward: { label: '邀请奖励', color: 'geekblue' },
  tip_send: { label: '打赏支出', color: 'orange' },
  tip_receive: { label: '打赏收入', color: 'green' },
  mod_purchase: { label: '模组购买', color: 'volcano' },
  mod_sale: { label: '模组收益', color: 'green' },
}

const TX_TYPE_SELECT_OPTIONS = Object.entries(TX_TYPE_META_MAP).map(([value, meta]) => ({
  value,
  label: `${meta.label} (${value})`,
}))

const CURRENCY_SELECT_OPTIONS: Array<{ value: 'star' | 'moon'; label: string }> = [
  { value: 'star', label: '星元 (star)' },
  { value: 'moon', label: '月华 (moon)' },
]

function buildFinanceQueryParams(filters: FinanceFilterValues, page: number, pageSize: number) {
  const params: {
    page: number
    page_size: number
    user_id?: string
    tx_type?: string
    currency?: 'star' | 'moon'
    idempotency_key?: string
  } = {
    page,
    page_size: pageSize,
  }
  const userId = filters.user_id?.trim()
  const txType = filters.tx_type?.trim()
  const idemKey = filters.idempotency_key?.trim()
  if (userId) params.user_id = userId
  if (txType) params.tx_type = txType
  if (filters.currency) params.currency = filters.currency
  if (idemKey) params.idempotency_key = idemKey
  return params
}

/**
 * 全站不可变资金流水账本与强幂等调账/冲正工作台。
 * 资金流水严格只追加不可修改或删除；调账与冲正操作受动态 RBAC 权限码与幂等键保护。
 */
export function FinancePage() {
  const { message } = App.useApp()
  const queryClient = useQueryClient()
  const [filterForm] = Form.useForm<FinanceFilterValues>()

  const [appliedFilters, setAppliedFilters] = useState<FinanceFilterValues>({})
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [adjustModalOpen, setAdjustModalOpen] = useState(false)
  const [refundTarget, setRefundTarget] = useState<ApiSchema<'AdminWalletTransactionOut'> | null>(null)

  const queryParams = useMemo(
    () => buildFinanceQueryParams(appliedFilters, page, pageSize),
    [appliedFilters, page, pageSize],
  )

  const ledgerQuery = useQuery({
    queryKey: queryKeys.walletLedger(queryParams),
    queryFn: ({ signal }) => fetchAdminFinanceTransactions(queryParams, signal),
  })

  const handleCopyText = async (value: string, label: string) => {
    const copied = await copyTextToClipboard(value)
    if (copied) {
      message.success(`已复制${label}`)
    } else {
      message.warning('当前环境不支持自动复制，请手动选择复制')
    }
  }

  const handleFilterSubmit = (values: FinanceFilterValues) => {
    setPage(1)
    setAppliedFilters({
      user_id: values.user_id?.trim() || undefined,
      tx_type: values.tx_type?.trim() || undefined,
      currency: values.currency || undefined,
      idempotency_key: values.idempotency_key?.trim() || undefined,
    })
  }

  const handleFilterReset = () => {
    filterForm.resetFields()
    setPage(1)
    setAppliedFilters({})
  }

  const handleRefresh = async () => {
    const res = await ledgerQuery.refetch()
    if (res.isError) {
      message.error(extractErrorMessage(res.error, '刷新资金流水账本失败'))
      return
    }
    message.success('资金流水账本已刷新')
  }

  const handleMutationSuccess = () => {
    void queryClient.invalidateQueries({ queryKey: queryKeys.walletLedger() })
  }

  const columns: ColumnsType<ApiSchema<'AdminWalletTransactionOut'>> = [
    {
      title: '流水 ID',
      dataIndex: 'id',
      key: 'id',
      width: 168,
      render: (id: string) => (
        <div className="flex items-center gap-1">
          <Tooltip title={id}>
            <span className="font-mono text-xs text-[var(--sa-text)]">{shortUuid(id)}</span>
          </Tooltip>
          <Button
            type="text"
            size="small"
            icon={<Copy className="h-3 w-3" aria-hidden="true" />}
            aria-label={`复制流水 ID ${id}`}
            onClick={() => {
              void handleCopyText(id, '流水 ID')
            }}
          />
        </div>
      ),
    },
    {
      title: '归属用户',
      dataIndex: 'user_id',
      key: 'user',
      width: 210,
      render: (_userId: string, record) => (
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="truncate text-xs font-medium text-[var(--sa-text)]">
            {record.username || record.user_email || shortUuid(record.user_id)}
          </span>
          <div className="flex items-center gap-1 text-[11px] text-[var(--sa-text-muted)]">
            <Tooltip title={record.user_id}>
              <span className="truncate font-mono">
                {record.username && record.user_email ? `${record.user_email} · ` : ''}
                {shortUuid(record.user_id)}
              </span>
            </Tooltip>
            <Button
              type="text"
              size="small"
              icon={<Copy className="h-3 w-3" aria-hidden="true" />}
              aria-label={`复制用户 ID ${record.user_id}`}
              onClick={() => {
                void handleCopyText(record.user_id, '用户 UUID')
              }}
            />
          </div>
        </div>
      ),
    },
    {
      title: '流水类型',
      dataIndex: 'tx_type',
      key: 'tx_type',
      width: 116,
      render: (txType: string) => {
        const meta = TX_TYPE_META_MAP[txType]
        return (
          <Tooltip title={txType}>
            <Tag color={meta?.color ?? 'default'}>{meta?.label ?? txType}</Tag>
          </Tooltip>
        )
      },
    },
    {
      title: '币种',
      dataIndex: 'currency',
      key: 'currency',
      width: 86,
      render: (currency: 'star' | 'moon') => (
        <Tag color={currency === 'star' ? 'gold' : 'purple'}>{currency === 'star' ? '星元' : '月华'}</Tag>
      ),
    },
    {
      title: '变动金额',
      dataIndex: 'amount',
      key: 'amount',
      width: 124,
      align: 'right',
      render: (amount: number) => {
        const isPositive = amount > 0
        const isNegative = amount < 0
        const formatted = isPositive
          ? `+${formatInteger(amount)}`
          : isNegative
            ? `-${formatInteger(Math.abs(amount))}`
            : '0'
        return (
          <span
            className={`font-mono font-semibold tabular-nums ${
              isPositive
                ? 'text-emerald-600 dark:text-emerald-400'
                : isNegative
                  ? 'text-rose-600 dark:text-rose-400'
                  : 'text-[var(--sa-text-muted)]'
            }`}
          >
            {formatted}
          </span>
        )
      },
    },
    {
      title: '变动后余额',
      dataIndex: 'balance_after',
      key: 'balance_after',
      width: 124,
      align: 'right',
      render: (balanceAfter: number) => (
        <span className="font-mono text-xs tabular-nums text-[var(--sa-text)]">{formatInteger(balanceAfter)}</span>
      ),
    },
    {
      title: '幂等键',
      dataIndex: 'idempotency_key',
      key: 'idempotency_key',
      width: 184,
      render: (idemKey: string) => (
        <div className="flex min-w-0 items-center gap-1">
          <Tooltip title={idemKey}>
            <span className="max-w-36 truncate font-mono text-xs text-[var(--sa-text-secondary)]">{idemKey}</span>
          </Tooltip>
          <Button
            type="text"
            size="small"
            icon={<Copy className="h-3 w-3" aria-hidden="true" />}
            aria-label={`复制幂等键 ${idemKey}`}
            onClick={() => {
              void handleCopyText(idemKey, '幂等键')
            }}
          />
        </div>
      ),
    },
    {
      title: '说明',
      dataIndex: 'description',
      key: 'description',
      width: 220,
      render: (description: string | undefined, record) => (
        <div className="flex min-w-0 flex-col gap-0.5">
          <Tooltip title={description || undefined}>
            <span className="truncate text-xs text-[var(--sa-text)]">{description || '—'}</span>
          </Tooltip>
          {record.related_tx_id ? (
            <Tooltip title={`关联原流水 ID: ${record.related_tx_id}`}>
              <span className="truncate font-mono text-[11px] text-[var(--sa-text-muted)]">
                关联: {shortUuid(record.related_tx_id)}
              </span>
            </Tooltip>
          ) : null}
        </div>
      ),
    },
    {
      title: '入账时间',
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
      width: 112,
      render: (_value: unknown, record) => {
        const canRefund = record.amount < 0 && record.tx_type !== 'admin_refund'
        if (!canRefund) {
          return <span className="text-xs text-[var(--sa-text-muted)]">—</span>
        }
        return (
          <PermissionGuard
            code="admin:finance:refund"
            fallback={<span className="text-xs text-[var(--sa-text-muted)]">—</span>}
          >
            <Button
              type="link"
              size="small"
              danger
              icon={<RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => setRefundTarget(record)}
            >
              反向冲正
            </Button>
          </PermissionGuard>
        )
      },
    },
  ]

  return (
    <div className="mx-auto flex w-full max-w-[1600px] min-w-0 flex-col gap-5">
      <div className="sa-card flex flex-wrap items-center justify-between gap-4 p-5">
        <div className="flex min-w-0 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <Wallet className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
            <h2 className="m-0 text-base font-semibold text-[var(--sa-text)]">财务账本与强幂等调账中心</h2>
            <Tag color="gold">只追加不可变账本</Tag>
          </div>
          <p className="m-0 text-xs text-[var(--sa-text-muted)]">
            全站资金流水受只追加账本保护，严禁修改或删除；人工调账与扣费单据反向冲正均强制校验 Idempotency-Key
            并落库审计。
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <Button
            loading={ledgerQuery.isFetching}
            icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => {
              void handleRefresh()
            }}
          >
            刷新
          </Button>
          <PermissionGuard code="admin:finance:adjust">
            <Button
              type="primary"
              icon={<PlusCircle className="h-4 w-4" aria-hidden="true" />}
              onClick={() => setAdjustModalOpen(true)}
            >
              人工资金调账
            </Button>
          </PermissionGuard>
        </div>
      </div>

      <div className="sa-card p-4">
        <Form<FinanceFilterValues>
          form={filterForm}
          layout="vertical"
          onFinish={handleFilterSubmit}
          className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-5"
        >
          <Form.Item label="用户 ID" name="user_id" className="mb-0">
            <Input allowClear className="font-mono" placeholder="按目标用户 UUID 检索" />
          </Form.Item>
          <Form.Item label="流水类型" name="tx_type" className="mb-0">
            <Select allowClear placeholder="全部流水类型" options={TX_TYPE_SELECT_OPTIONS} />
          </Form.Item>
          <Form.Item label="币种" name="currency" className="mb-0">
            <Select allowClear placeholder="全部币种" options={CURRENCY_SELECT_OPTIONS} />
          </Form.Item>
          <Form.Item label="幂等键" name="idempotency_key" className="mb-0">
            <Input allowClear className="font-mono" placeholder="按 Idempotency-Key 检索" />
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
        {ledgerQuery.isError ? (
          <Alert
            type="error"
            showIcon
            message="资金流水账本加载失败"
            description={extractErrorMessage(ledgerQuery.error, '请检查管理后台服务状态与财务只读权限')}
          />
        ) : null}

        <Table<ApiSchema<'AdminWalletTransactionOut'>>
          rowKey="id"
          size="middle"
          columns={columns}
          dataSource={ledgerQuery.data?.items ?? []}
          loading={ledgerQuery.isPending || ledgerQuery.isFetching}
          scroll={{ x: 1460 }}
          pagination={{
            current: page,
            pageSize,
            total: ledgerQuery.data?.total ?? 0,
            showSizeChanger: true,
            pageSizeOptions: ['20', '50', '100'],
            showTotal: (total) => `共 ${formatInteger(total)} 条不可变流水`,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPageSize !== pageSize ? 1 : nextPage)
              setPageSize(nextPageSize)
            },
          }}
        />
      </div>

      <WalletAdjustModal
        open={adjustModalOpen}
        onClose={() => setAdjustModalOpen(false)}
        onSuccess={handleMutationSuccess}
      />

      <TransactionRefundModal
        transaction={refundTarget}
        onClose={() => setRefundTarget(null)}
        onSuccess={handleMutationSuccess}
      />
    </div>
  )
}
