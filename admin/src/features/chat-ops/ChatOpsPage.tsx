import { useQuery } from '@tanstack/react-query'
import { Alert, App, Button, Form, Input, Select, Table, Tag, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { Copy, GitBranch, MessagesSquare, Pin, RefreshCw, Search } from 'lucide-react'
import { useMemo, useState } from 'react'
import { fetchAdminChatSessions } from '@/services/adminOpsApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatDateTime, formatInteger, shortUuid } from '@/utils/format'
import { ChatTranscriptDrawer } from './ChatTranscriptDrawer'

type ChatSessionItem = ApiSchema<'AdminChatSessionItemOut'>

interface ChatOpsFilterValues {
  keyword?: string
  user_id?: string
  character_id?: string
  is_archived?: 'true' | 'false'
}

const ARCHIVED_FILTER_OPTIONS: Array<{ value: 'true' | 'false'; label: string }> = [
  { value: 'false', label: '活跃未归档' },
  { value: 'true', label: '已归档' },
]

function buildChatSessionsQueryParams(filters: ChatOpsFilterValues, page: number, pageSize: number) {
  const params: {
    page: number
    page_size: number
    keyword?: string
    user_id?: string
    character_id?: string
    is_archived?: boolean
  } = {
    page,
    page_size: pageSize,
  }
  const keyword = filters.keyword?.trim()
  const userId = filters.user_id?.trim()
  const characterId = filters.character_id?.trim()
  if (keyword) params.keyword = keyword
  if (userId) params.user_id = userId
  if (characterId) params.character_id = characterId
  if (filters.is_archived === 'true') params.is_archived = true
  if (filters.is_archived === 'false') params.is_archived = false
  return params
}

/**
 * 全站叙事对话会话检索与分支感知只读审计台。
 * 严格保持只读审计边界，不提供任何对话内容编辑或删除入口。
 */
export function ChatOpsPage() {
  const { message } = App.useApp()
  const [filterForm] = Form.useForm<ChatOpsFilterValues>()

  const [appliedFilters, setAppliedFilters] = useState<ChatOpsFilterValues>({})
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null)

  const queryParams = useMemo(
    () => buildChatSessionsQueryParams(appliedFilters, page, pageSize),
    [appliedFilters, page, pageSize],
  )

  const sessionsQuery = useQuery({
    queryKey: queryKeys.chatSessions(queryParams),
    queryFn: ({ signal }) => fetchAdminChatSessions(queryParams, signal),
  })

  const handleCopy = async (value: string, label: string) => {
    const copied = await copyTextToClipboard(value)
    if (copied) {
      message.success(`已复制${label}`)
    } else {
      message.warning('当前环境不支持自动复制，请手动选择复制')
    }
  }

  const handleFilterSubmit = (values: ChatOpsFilterValues) => {
    setPage(1)
    setAppliedFilters({
      keyword: values.keyword?.trim() || undefined,
      user_id: values.user_id?.trim() || undefined,
      character_id: values.character_id?.trim() || undefined,
      is_archived: values.is_archived || undefined,
    })
  }

  const handleFilterReset = () => {
    filterForm.resetFields()
    setPage(1)
    setAppliedFilters({})
  }

  const handleRefresh = async () => {
    const res = await sessionsQuery.refetch()
    if (res.isError) {
      message.error(extractErrorMessage(res.error, '刷新对话会话列表失败'))
      return
    }
    message.success('对话会话列表已刷新')
  }

  const columns: ColumnsType<ChatSessionItem> = [
    {
      title: '会话标题 / ID',
      dataIndex: 'title',
      key: 'session',
      width: 260,
      render: (_title: string | undefined, record) => (
        <div className="flex min-w-0 flex-col gap-0.5">
          <div className="flex items-center gap-1.5">
            {record.is_pinned ? (
              <Tooltip title="已置顶会话">
                <Pin className="h-3 w-3 shrink-0 text-[var(--sa-accent)]" aria-hidden="true" />
              </Tooltip>
            ) : null}
            <Tooltip title={record.title || '未命名会话'}>
              <span className="truncate text-xs font-semibold text-[var(--sa-text)]">
                {record.title || '未命名会话'}
              </span>
            </Tooltip>
          </div>
          <div className="flex items-center gap-1 text-[11px] text-[var(--sa-text-muted)]">
            <Tooltip title={record.id}>
              <span className="font-mono">{shortUuid(record.id)}</span>
            </Tooltip>
            <Button
              type="text"
              size="small"
              icon={<Copy className="h-3 w-3" aria-hidden="true" />}
              aria-label={`复制会话 ID ${record.id}`}
              onClick={() => {
                void handleCopy(record.id, '会话 UUID')
              }}
            />
          </div>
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
                void handleCopy(record.user_id, '用户 UUID')
              }}
            />
          </div>
        </div>
      ),
    },
    {
      title: '角色卡',
      dataIndex: 'character_id',
      key: 'character',
      width: 196,
      render: (_characterId: string, record) => (
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="truncate text-xs font-medium text-[var(--sa-text)]">
            {record.character_name || shortUuid(record.character_id)}
          </span>
          <div className="flex items-center gap-1 text-[11px] text-[var(--sa-text-muted)]">
            <Tooltip title={record.character_id}>
              <span className="font-mono">{shortUuid(record.character_id)}</span>
            </Tooltip>
            <Button
              type="text"
              size="small"
              icon={<Copy className="h-3 w-3" aria-hidden="true" />}
              aria-label={`复制角色卡 ID ${record.character_id}`}
              onClick={() => {
                void handleCopy(record.character_id, '角色卡 UUID')
              }}
            />
          </div>
        </div>
      ),
    },
    {
      title: '分支数',
      dataIndex: 'branch_count',
      key: 'branch_count',
      width: 96,
      align: 'right',
      render: (branchCount: number | undefined) => (
        <span className="font-mono text-xs tabular-nums text-[var(--sa-text)]">{formatInteger(branchCount)}</span>
      ),
    },
    {
      title: '消息数',
      dataIndex: 'message_count',
      key: 'message_count',
      width: 100,
      align: 'right',
      render: (messageCount: number | undefined) => (
        <span className="font-mono text-xs tabular-nums text-[var(--sa-text)]">{formatInteger(messageCount)}</span>
      ),
    },
    {
      title: '归档状态',
      dataIndex: 'is_archived',
      key: 'is_archived',
      width: 104,
      render: (isArchived: boolean) =>
        isArchived ? <Tag color="default">已归档</Tag> : <Tag color="processing">活跃</Tag>,
    },
    {
      title: '最后活跃时间',
      dataIndex: 'last_message_at',
      key: 'last_message_at',
      width: 168,
      render: (lastMessageAt: string | null | undefined, record) => (
        <span className="font-mono text-xs tabular-nums text-[var(--sa-text-secondary)]">
          {formatDateTime(lastMessageAt ?? record.updated_at)}
        </span>
      ),
    },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 132,
      render: (_value: unknown, record) => (
        <Button
          type="link"
          size="small"
          icon={<GitBranch className="h-3.5 w-3.5" aria-hidden="true" />}
          onClick={() => setActiveSessionId(record.id)}
        >
          查看分支记录
        </Button>
      ),
    },
  ]

  return (
    <div className="mx-auto flex w-full max-w-[1600px] min-w-0 flex-col gap-5">
      <div className="sa-card flex flex-wrap items-center justify-between gap-4 p-5">
        <div className="flex min-w-0 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <MessagesSquare className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
            <h2 className="m-0 text-base font-semibold text-[var(--sa-text)]">对话与分支只读审计台</h2>
            <Tag color="blue">严格只读取证</Tag>
          </div>
          <p className="m-0 text-xs text-[var(--sa-text-muted)]">
            按会话、用户或角色卡回溯多分支 DAG 对话记录、思考链与上下文管线追踪数据，后台严格不开放编辑或删除权限。
          </p>
        </div>
        <Button
          loading={sessionsQuery.isFetching}
          icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
          onClick={() => {
            void handleRefresh()
          }}
        >
          刷新
        </Button>
      </div>

      <div className="sa-card p-4">
        <Form<ChatOpsFilterValues>
          form={filterForm}
          layout="vertical"
          onFinish={handleFilterSubmit}
          className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-5"
        >
          <Form.Item label="关键词" name="keyword" className="mb-0">
            <Input allowClear placeholder="按会话标题检索" />
          </Form.Item>
          <Form.Item label="用户 ID" name="user_id" className="mb-0">
            <Input allowClear className="font-mono" placeholder="按用户 UUID 筛选" />
          </Form.Item>
          <Form.Item label="角色卡 ID" name="character_id" className="mb-0">
            <Input allowClear className="font-mono" placeholder="按角色卡 UUID 筛选" />
          </Form.Item>
          <Form.Item label="归档状态" name="is_archived" className="mb-0">
            <Select allowClear placeholder="全部归档状态" options={ARCHIVED_FILTER_OPTIONS} />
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
        {sessionsQuery.isError ? (
          <Alert
            type="error"
            showIcon
            message="对话会话列表加载失败"
            description={extractErrorMessage(sessionsQuery.error, '请检查管理后台服务状态与对话审计只读权限')}
          />
        ) : null}

        <Table<ChatSessionItem>
          rowKey="id"
          size="middle"
          columns={columns}
          dataSource={sessionsQuery.data?.items ?? []}
          loading={sessionsQuery.isPending || sessionsQuery.isFetching}
          scroll={{ x: 1320 }}
          pagination={{
            current: page,
            pageSize,
            total: sessionsQuery.data?.total ?? 0,
            showSizeChanger: true,
            pageSizeOptions: ['20', '50', '100'],
            showTotal: (total) => `共 ${formatInteger(total)} 条对话会话`,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPageSize !== pageSize ? 1 : nextPage)
              setPageSize(nextPageSize)
            },
          }}
        />
      </div>

      <ChatTranscriptDrawer sessionId={activeSessionId} onClose={() => setActiveSessionId(null)} />
    </div>
  )
}
