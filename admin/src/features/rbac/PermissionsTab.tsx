import { useQuery } from '@tanstack/react-query'
import { Alert, App, Button, Input, Select, Table, Tag, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { Copy, Lock, RefreshCw, Search } from 'lucide-react'
import { useMemo, useState } from 'react'
import { fetchPermissions } from '@/services/adminRbacApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatInteger } from '@/utils/format'

type PermissionNode = ApiSchema<'PermissionNode'>
type ResourceType = PermissionNode['resource_type']

const RESOURCE_TYPE_META: Record<ResourceType, { label: string; color: string }> = {
  menu: { label: '菜单 menu', color: 'blue' },
  button: { label: '按钮 button', color: 'gold' },
  api: { label: '接口 api', color: 'purple' },
}

const RESOURCE_TYPE_OPTIONS: Array<{ value: ResourceType; label: string }> = [
  { value: 'menu', label: '菜单 (menu)' },
  { value: 'button', label: '按钮 (button)' },
  { value: 'api', label: '接口 (api)' },
]

function filterPermissionTree(nodes: PermissionNode[], keyword: string, resourceType?: ResourceType): PermissionNode[] {
  const normalized = keyword.trim().toLowerCase()
  const filtered: PermissionNode[] = []

  for (const node of nodes) {
    const childMatches =
      node.children && node.children.length > 0 ? filterPermissionTree(node.children, keyword, resourceType) : []
    const matchesKeyword =
      !normalized ||
      node.name.toLowerCase().includes(normalized) ||
      node.code.toLowerCase().includes(normalized) ||
      (node.route_path ?? '').toLowerCase().includes(normalized) ||
      node.resource_type.toLowerCase().includes(normalized)
    const matchesType = !resourceType || node.resource_type === resourceType

    if ((matchesKeyword && matchesType) || childMatches.length > 0) {
      filtered.push({
        ...node,
        children: childMatches.length > 0 ? childMatches : undefined,
      })
    }
  }

  return filtered
}

function collectPermissionStats(nodes: PermissionNode[]): { total: number; expandableKeys: string[] } {
  let total = 0
  const expandableKeys: string[] = []
  const walk = (list: PermissionNode[]) => {
    for (const item of list) {
      total += 1
      if (item.children && item.children.length > 0) {
        expandableKeys.push(item.id)
        walk(item.children)
      }
    }
  }
  walk(nodes)
  return { total, expandableKeys }
}

/**
 * 细粒度只读权限目录树面板。
 * 支持本地关键字与资源类型检索，按 menu/button/api 彩色标识并提供权限码一键复制。
 */
export function PermissionsTab() {
  const { message } = App.useApp()
  const [keyword, setKeyword] = useState('')
  const [resourceType, setResourceType] = useState<ResourceType | undefined>(undefined)
  const [expandedRowKeys, setExpandedRowKeys] = useState<string[] | undefined>(undefined)

  const permissionsQuery = useQuery({
    queryKey: queryKeys.permissions(),
    queryFn: ({ signal }) => fetchPermissions(signal),
  })

  const filteredTree = useMemo(
    () => filterPermissionTree(permissionsQuery.data ?? [], keyword, resourceType),
    [permissionsQuery.data, keyword, resourceType],
  )

  const stats = useMemo(() => collectPermissionStats(filteredTree), [filteredTree])
  const isFiltering = Boolean(keyword.trim() || resourceType)
  const effectiveExpandedKeys = isFiltering ? stats.expandableKeys : (expandedRowKeys ?? stats.expandableKeys)

  const handleCopyCode = async (code: string) => {
    const copied = await copyTextToClipboard(code)
    if (copied) {
      message.success(`已复制权限码 ${code}`)
    } else {
      message.warning('当前环境不支持自动复制，请手动选择复制')
    }
  }

  const handleRefresh = async () => {
    const res = await permissionsQuery.refetch()
    if (res.isError) {
      message.error(extractErrorMessage(res.error, '刷新权限目录树失败'))
      return
    }
    message.success('权限目录树已刷新')
  }

  const columns: ColumnsType<PermissionNode> = [
    {
      title: '权限名称',
      dataIndex: 'name',
      key: 'name',
      width: 240,
      render: (name: string) => <span className="font-medium text-[var(--sa-text)]">{name}</span>,
    },
    {
      title: '资源类型',
      dataIndex: 'resource_type',
      key: 'resource_type',
      width: 128,
      render: (type: ResourceType) => {
        const meta = RESOURCE_TYPE_META[type]
        return <Tag color={meta.color}>{meta.label}</Tag>
      },
    },
    {
      title: '权限码',
      dataIndex: 'code',
      key: 'code',
      width: 280,
      render: (code: string) => (
        <div className="flex min-w-0 items-center gap-1">
          <Tooltip title={code}>
            <span className="truncate font-mono text-xs text-[var(--sa-text)]">{code}</span>
          </Tooltip>
          <Tooltip title="复制权限码">
            <Button
              type="text"
              size="small"
              icon={<Copy className="h-3 w-3" aria-hidden="true" />}
              aria-label={`复制权限码 ${code}`}
              onClick={() => {
                void handleCopyCode(code)
              }}
            />
          </Tooltip>
        </div>
      ),
    },
    {
      title: '菜单路由',
      dataIndex: 'route_path',
      key: 'route_path',
      width: 180,
      render: (routePath: string | undefined) => (
        <span className="font-mono text-xs text-[var(--sa-text-secondary)]">{routePath || '—'}</span>
      ),
    },
    {
      title: '排序',
      dataIndex: 'sort_order',
      key: 'sort_order',
      width: 88,
      align: 'right',
      render: (sortOrder: number | undefined) => (
        <span className="font-mono text-xs tabular-nums text-[var(--sa-text-secondary)]">
          {formatInteger(sortOrder ?? 0)}
        </span>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 96,
      render: (status: PermissionNode['status']) => (
        <Tag color={status === 'active' ? 'success' : 'default'}>{status === 'active' ? '启用' : '停用'}</Tag>
      ),
    },
  ]

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-1 flex-wrap items-center gap-2.5">
          <Input
            allowClear
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
            prefix={<Search className="h-3.5 w-3.5 text-[var(--sa-text-muted)]" aria-hidden="true" />}
            placeholder="按权限名称、权限码或路由路径过滤"
            className="w-full max-w-xs"
          />
          <Select<ResourceType>
            allowClear
            value={resourceType}
            onChange={(value) => setResourceType(value)}
            placeholder="全部资源类型"
            options={RESOURCE_TYPE_OPTIONS}
            className="w-40"
          />
          <Tag color="default" icon={<Lock className="mr-1 inline h-3 w-3" aria-hidden="true" />}>
            只读目录 · {formatInteger(stats.total)} 项
          </Tag>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!isFiltering && stats.expandableKeys.length > 0 ? (
            <Button
              onClick={() => {
                setExpandedRowKeys(effectiveExpandedKeys.length > 0 ? [] : stats.expandableKeys)
              }}
            >
              {effectiveExpandedKeys.length > 0 ? '全部折叠' : '全部展开'}
            </Button>
          ) : null}
          <Button
            loading={permissionsQuery.isFetching}
            icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => {
              void handleRefresh()
            }}
          >
            刷新
          </Button>
        </div>
      </div>

      {permissionsQuery.isError ? (
        <Alert
          type="error"
          showIcon
          message="权限目录树加载失败"
          description={extractErrorMessage(permissionsQuery.error, '请检查管理后台服务状态与权限只读权限')}
        />
      ) : null}

      <div className="min-w-0 overflow-x-auto">
        <Table<PermissionNode>
          rowKey="id"
          size="middle"
          columns={columns}
          dataSource={filteredTree}
          loading={permissionsQuery.isPending || permissionsQuery.isFetching}
          pagination={false}
          scroll={{ x: 960 }}
          expandable={{
            expandedRowKeys: effectiveExpandedKeys,
            onExpandedRowsChange: (keys) => setExpandedRowKeys(keys.map(String)),
          }}
          locale={{ emptyText: isFiltering ? '未检索到匹配的权限条目' : '暂无权限目录数据' }}
        />
      </div>
    </div>
  )
}
