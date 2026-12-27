import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Alert, App, Button, Form, Input, Select, Table, Tag, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { Copy, FileSearch, RefreshCw, Search, ShieldCheck } from 'lucide-react'
import { useMemo, useState } from 'react'
import { fetchAdminCharacters } from '@/services/adminOpsApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatDateTime, formatInteger, shortUuid } from '@/utils/format'
import { CharacterReviewDrawer } from './CharacterReviewDrawer'

type CharacterItem = ApiSchema<'AdminCharacterItemOut'>
type CharacterStatus = ApiSchema<'CharacterStatus'>

interface CharactersFilterValues {
  keyword?: string
  status?: CharacterStatus
  category?: string
  is_nsfw?: 'true' | 'false'
}

const CHARACTER_STATUS_META: Record<CharacterStatus, { label: string; color: string }> = {
  draft: { label: '草稿 / 待审', color: 'gold' },
  published: { label: '已上架', color: 'success' },
  private: { label: '私密', color: 'default' },
  banned: { label: '已封禁', color: 'error' },
  deleted: { label: '已删除', color: 'default' },
}

const CHARACTER_STATUS_OPTIONS: Array<{ value: CharacterStatus; label: string }> = [
  { value: 'draft', label: '草稿 / 待审 (draft)' },
  { value: 'published', label: '已上架 (published)' },
  { value: 'private', label: '私密 (private)' },
  { value: 'banned', label: '已封禁 (banned)' },
  { value: 'deleted', label: '已删除 (deleted)' },
]

const NSFW_FILTER_OPTIONS: Array<{ value: 'true' | 'false'; label: string }> = [
  { value: 'true', label: '仅看 NSFW 敏感' },
  { value: 'false', label: '仅看常规非 NSFW' },
]

function buildCharactersQueryParams(filters: CharactersFilterValues, page: number, pageSize: number) {
  const params: {
    page: number
    page_size: number
    keyword?: string
    status?: string
    category?: string
    is_nsfw?: boolean
  } = {
    page,
    page_size: pageSize,
  }
  const keyword = filters.keyword?.trim()
  const category = filters.category?.trim()
  if (keyword) params.keyword = keyword
  if (filters.status) params.status = filters.status
  if (category) params.category = category
  if (filters.is_nsfw === 'true') params.is_nsfw = true
  if (filters.is_nsfw === 'false') params.is_nsfw = false
  return params
}

/**
 * 全站角色卡内容安全审阅列表页面。
 * 支持按关键词、状态、题材分类与 NSFW 分级分页筛选，并提供审阅抽屉入口完成上架、封禁或退回草稿决策。
 */
export function CharactersReviewPage() {
  const { message } = App.useApp()
  const queryClient = useQueryClient()
  const [filterForm] = Form.useForm<CharactersFilterValues>()

  const [appliedFilters, setAppliedFilters] = useState<CharactersFilterValues>({})
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [reviewCharacterId, setReviewCharacterId] = useState<string | null>(null)

  const queryParams = useMemo(
    () => buildCharactersQueryParams(appliedFilters, page, pageSize),
    [appliedFilters, page, pageSize],
  )

  const charactersQuery = useQuery({
    queryKey: queryKeys.characters(queryParams),
    queryFn: ({ signal }) => fetchAdminCharacters(queryParams, signal),
  })

  const handleCopy = async (value: string, label: string) => {
    const copied = await copyTextToClipboard(value)
    if (copied) {
      message.success(`已复制${label}`)
    } else {
      message.warning('当前环境不支持自动复制，请手动选择复制')
    }
  }

  const handleFilterSubmit = (values: CharactersFilterValues) => {
    setPage(1)
    setAppliedFilters({
      keyword: values.keyword?.trim() || undefined,
      status: values.status || undefined,
      category: values.category?.trim() || undefined,
      is_nsfw: values.is_nsfw || undefined,
    })
  }

  const handleFilterReset = () => {
    filterForm.resetFields()
    setPage(1)
    setAppliedFilters({})
  }

  const handleRefresh = async () => {
    const res = await charactersQuery.refetch()
    if (res.isError) {
      message.error(extractErrorMessage(res.error, '刷新角色卡审核列表失败'))
      return
    }
    message.success('角色卡审核列表已刷新')
  }

  const handleReviewed = () => {
    void queryClient.invalidateQueries({ queryKey: queryKeys.characters() })
  }

  const columns: ColumnsType<CharacterItem> = [
    {
      title: '角色卡信息',
      dataIndex: 'name',
      key: 'character',
      width: 260,
      render: (_name: string, record) => (
        <div className="flex min-w-0 flex-col gap-0.5">
          <Tooltip title={record.name}>
            <span className="truncate text-xs font-semibold text-[var(--sa-text)]">{record.name}</span>
          </Tooltip>
          <Tooltip title={record.tagline || undefined}>
            <span className="truncate text-[11px] text-[var(--sa-text-secondary)]">
              {record.tagline || '暂无一句话简介'}
            </span>
          </Tooltip>
          <div className="flex items-center gap-1 text-[11px] text-[var(--sa-text-muted)]">
            <Tooltip title={record.id}>
              <span className="font-mono">{shortUuid(record.id)}</span>
            </Tooltip>
            <Button
              type="text"
              size="small"
              icon={<Copy className="h-3 w-3" aria-hidden="true" />}
              aria-label={`复制角色卡 ID ${record.id}`}
              onClick={() => {
                void handleCopy(record.id, '角色卡 ID')
              }}
            />
          </div>
        </div>
      ),
    },
    {
      title: '创作者',
      dataIndex: 'creator_id',
      key: 'creator',
      width: 204,
      render: (_creatorId: string, record) => (
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="truncate text-xs font-medium text-[var(--sa-text)]">
            {record.creator_username || record.creator_email || shortUuid(record.creator_id)}
          </span>
          <div className="flex items-center gap-1 text-[11px] text-[var(--sa-text-muted)]">
            <Tooltip title={record.creator_id}>
              <span className="truncate font-mono">
                {record.creator_username && record.creator_email ? `${record.creator_email} · ` : ''}
                {shortUuid(record.creator_id)}
              </span>
            </Tooltip>
            <Button
              type="text"
              size="small"
              icon={<Copy className="h-3 w-3" aria-hidden="true" />}
              aria-label={`复制创作者 ID ${record.creator_id}`}
              onClick={() => {
                void handleCopy(record.creator_id, '创作者 UUID')
              }}
            />
          </div>
        </div>
      ),
    },
    {
      title: '分类与分级',
      dataIndex: 'category',
      key: 'category',
      width: 170,
      render: (category: string, record) => (
        <div className="flex flex-wrap items-center gap-1">
          <Tag>{category}</Tag>
          {record.is_nsfw ? <Tag color="magenta">NSFW</Tag> : <Tag color="blue">常规</Tag>}
        </div>
      ),
    },
    {
      title: '规范版本',
      dataIndex: 'spec_version',
      key: 'spec_version',
      width: 96,
      render: (specVersion: 'v2' | 'v3') => (
        <Tag color={specVersion === 'v3' ? 'purple' : 'geekblue'}>ST {specVersion.toUpperCase()}</Tag>
      ),
    },
    {
      title: '审核状态',
      dataIndex: 'status',
      key: 'status',
      width: 112,
      render: (status: CharacterStatus) => {
        const meta = CHARACTER_STATUS_META[status]
        return <Tag color={meta.color}>{meta.label}</Tag>
      },
    },
    {
      title: '互动热度',
      key: 'metrics',
      width: 210,
      render: (_value: unknown, record) => (
        <div className="flex flex-col gap-0.5 font-mono text-[11px] tabular-nums text-[var(--sa-text-secondary)]">
          <span>
            会话 {formatInteger(record.chat_count)} · 消息 {formatInteger(record.message_count)}
          </span>
          <span className="text-[var(--sa-text-muted)]">
            赞 {formatInteger(record.like_count)} · 藏 {formatInteger(record.favorite_count)} · 热度{' '}
            {formatInteger(record.hot_score)}
          </span>
        </div>
      ),
    },
    {
      title: '审核备注',
      dataIndex: 'review_note',
      key: 'review_note',
      width: 180,
      render: (reviewNote: string | undefined) => (
        <Tooltip title={reviewNote || undefined}>
          <span className="block max-w-40 truncate text-xs text-[var(--sa-text-secondary)]">{reviewNote || '—'}</span>
        </Tooltip>
      ),
    },
    {
      title: '更新时间',
      dataIndex: 'updated_at',
      key: 'updated_at',
      width: 168,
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
      width: 96,
      render: (_value: unknown, record) => (
        <Button
          type="link"
          size="small"
          icon={<FileSearch className="h-3.5 w-3.5" aria-hidden="true" />}
          onClick={() => setReviewCharacterId(record.id)}
        >
          审阅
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
            <h2 className="m-0 text-base font-semibold text-[var(--sa-text)]">角色卡内容安全审核台</h2>
            <Tag color="gold">纯文本防 XSS 审阅</Tag>
          </div>
          <p className="m-0 text-xs text-[var(--sa-text-muted)]">
            全站角色卡人设、提示词与序言 HTML 均严格以纯文本转义审阅，审核结论与备注强制落入不可篡改审计日志。
          </p>
        </div>
        <Button
          loading={charactersQuery.isFetching}
          icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
          onClick={() => {
            void handleRefresh()
          }}
        >
          刷新
        </Button>
      </div>

      <div className="sa-card p-4">
        <Form<CharactersFilterValues>
          form={filterForm}
          layout="vertical"
          onFinish={handleFilterSubmit}
          className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-5"
        >
          <Form.Item label="关键词" name="keyword" className="mb-0">
            <Input allowClear placeholder="按角色名称或标语检索" />
          </Form.Item>
          <Form.Item label="审核状态" name="status" className="mb-0">
            <Select allowClear placeholder="全部状态" options={CHARACTER_STATUS_OPTIONS} />
          </Form.Item>
          <Form.Item label="题材分类" name="category" className="mb-0">
            <Input allowClear placeholder="按分类标识筛选" />
          </Form.Item>
          <Form.Item label="NSFW 分级" name="is_nsfw" className="mb-0">
            <Select allowClear placeholder="全部分级" options={NSFW_FILTER_OPTIONS} />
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
        {charactersQuery.isError ? (
          <Alert
            type="error"
            showIcon
            message="角色卡列表加载失败"
            description={extractErrorMessage(charactersQuery.error, '请检查管理后台服务状态与角色审核权限')}
          />
        ) : null}

        <Table<CharacterItem>
          rowKey="id"
          size="middle"
          columns={columns}
          dataSource={charactersQuery.data?.items ?? []}
          loading={charactersQuery.isPending || charactersQuery.isFetching}
          scroll={{ x: 1480 }}
          pagination={{
            current: page,
            pageSize,
            total: charactersQuery.data?.total ?? 0,
            showSizeChanger: true,
            pageSizeOptions: ['20', '50', '100'],
            showTotal: (total) => `共 ${formatInteger(total)} 张角色卡`,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPageSize !== pageSize ? 1 : nextPage)
              setPageSize(nextPageSize)
            },
          }}
        />
      </div>

      <CharacterReviewDrawer
        characterId={reviewCharacterId}
        onClose={() => setReviewCharacterId(null)}
        onReviewed={handleReviewed}
      />
    </div>
  )
}
