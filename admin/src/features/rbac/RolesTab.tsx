import { useQuery, useQueryClient } from '@tanstack/react-query'
import type { TreeDataNode, TreeProps } from 'antd'
import { Alert, App, Button, Drawer, Form, Input, Radio, Skeleton, Table, Tag, Tooltip, Tree } from 'antd'
import type { Rule } from 'antd/es/form'
import type { ColumnsType } from 'antd/es/table'
import { Copy, Pencil, Plus, RefreshCw, Shield, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { PermissionGuard } from '@/components/auth/PermissionGuard'
import { createRole, deleteRole, fetchPermissions, fetchRoles, updateRole } from '@/services/adminRbacApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatDateTime, formatInteger } from '@/utils/format'

type RoleOut = ApiSchema<'RoleOut'>
type PermissionNode = ApiSchema<'PermissionNode'>
type RoleFormValues = { code: string; name: string; description?: string; status: 'active' | 'disabled' }

const CODE_RULES: Rule[] = [
  { required: true, message: '请输入角色编码' },
  { pattern: /^[A-Za-z0-9_:-]{1,64}$/, message: '仅支持 1-64 位字母、数字、下划线、冒号与连字符' },
]
const NAME_RULES: Rule[] = [
  { required: true, message: '请输入角色名称' },
  { max: 64, message: '角色名称不能超过 64 字' },
]
const STATUS_OPTIONS = [
  { value: 'active', label: '启用' },
  { value: 'disabled', label: '停用' },
]
const RESOURCE_META: Record<PermissionNode['resource_type'], { label: string; color: string }> = {
  menu: { label: '菜单', color: 'blue' },
  button: { label: '按钮', color: 'gold' },
  api: { label: '接口', color: 'purple' },
}

function toPermissionTreeData(nodes: PermissionNode[]): TreeDataNode[] {
  return nodes.map((node) => {
    const meta = RESOURCE_META[node.resource_type]
    return {
      key: node.id,
      title: (
        <span className="inline-flex flex-wrap items-center gap-1.5 text-xs">
          <span className="font-medium text-[var(--sa-text)]">{node.name}</span>
          <Tag color={meta.color} className="m-0">
            {meta.label}
          </Tag>
          <span className="font-mono text-[11px] text-[var(--sa-text-muted)]">{node.code}</span>
        </span>
      ),
      children: node.children?.length ? toPermissionTreeData(node.children) : undefined,
    }
  })
}

function collectPermissionMeta(nodes: PermissionNode[]): { allIds: string[]; parentIds: string[] } {
  const allIds: string[] = []
  const parentIds: string[] = []
  const walk = (list: PermissionNode[]) => {
    for (const item of list) {
      allIds.push(item.id)
      if (item.children?.length) {
        parentIds.push(item.id)
        walk(item.children)
      }
    }
  }
  walk(nodes)
  return { allIds, parentIds }
}

/**
 * 动态 RBAC 角色与权限树授权面板。
 * 系统内置角色标记受保护态并禁用删除；新建与编辑在抽屉中以复选权限树绑定 `permission_ids`。
 */
export function RolesTab() {
  const { message, modal } = App.useApp()
  const queryClient = useQueryClient()
  const [form] = Form.useForm<RoleFormValues>()

  const [drawerTarget, setDrawerTarget] = useState<RoleOut | 'new' | null>(null)
  const [selectedPermissionIds, setSelectedPermissionIds] = useState<string[]>([])
  const [expandedKeys, setExpandedKeys] = useState<string[] | undefined>(undefined)
  const [submitting, setSubmitting] = useState(false)

  const editingRole = drawerTarget && drawerTarget !== 'new' ? drawerTarget : null
  const rolesQuery = useQuery({ queryKey: queryKeys.roles(), queryFn: ({ signal }) => fetchRoles(signal) })
  const permissionsQuery = useQuery({
    queryKey: queryKeys.permissions(),
    queryFn: ({ signal }) => fetchPermissions(signal),
    enabled: drawerTarget !== null,
  })

  const permissionTreeData = useMemo(() => toPermissionTreeData(permissionsQuery.data ?? []), [permissionsQuery.data])
  const permissionMeta = useMemo(() => collectPermissionMeta(permissionsQuery.data ?? []), [permissionsQuery.data])
  const effectiveExpandedKeys = expandedKeys ?? permissionMeta.parentIds

  const openDrawer = (role: RoleOut | null) => {
    setDrawerTarget(role ?? 'new')
    setSelectedPermissionIds(role?.permission_ids ?? [])
    setExpandedKeys(undefined)
    form.resetFields()
    form.setFieldsValue({
      code: role?.code ?? '',
      name: role?.name ?? '',
      description: role?.description ?? '',
      status: role?.status ?? 'active',
    })
  }

  const closeDrawer = () => {
    if (submitting) return
    setDrawerTarget(null)
    setSelectedPermissionIds([])
  }

  const handleTreeCheck: TreeProps['onCheck'] = (checked) => {
    setSelectedPermissionIds((Array.isArray(checked) ? checked : checked.checked).map(String))
  }

  const handleRefresh = async () => {
    const res = await rolesQuery.refetch()
    message[res.isError ? 'error' : 'success'](
      res.isError ? extractErrorMessage(res.error, '刷新角色列表失败') : '角色列表已刷新',
    )
  }

  const handleSubmit = async () => {
    const values = await form.validateFields().catch(() => null)
    if (!values) return
    const common = {
      name: values.name.trim(),
      description: (values.description ?? '').trim(),
      status: values.status,
      permission_ids: selectedPermissionIds,
    }
    setSubmitting(true)
    try {
      if (editingRole) {
        await updateRole(editingRole.id, common)
        message.success('角色与权限授权已更新')
      } else {
        await createRole({ ...common, code: values.code.trim() })
        message.success('角色创建成功')
      }
      setDrawerTarget(null)
      setSelectedPermissionIds([])
      await queryClient.invalidateQueries({ queryKey: queryKeys.roles() })
    } catch (err) {
      message.error(extractErrorMessage(err, editingRole ? '更新角色失败' : '创建角色失败'))
    } finally {
      setSubmitting(false)
    }
  }

  const handleDelete = (role: RoleOut) => {
    if (role.is_system) return
    const openConfirmDialog = modal.confirm
    openConfirmDialog({
      title: '确认删除角色',
      okText: '确认删除',
      okButtonProps: { danger: true },
      content: (
        <div className="flex flex-col gap-1.5 pt-2 text-xs text-[var(--sa-text)]">
          <p className="m-0">
            即将删除自定义角色 <span className="font-semibold">{role.name}</span>（编码：
            <span className="font-mono">{role.code}</span>）。
          </p>
          <p className="m-0 text-[var(--sa-text-muted)]">若仍有管理员绑定该角色，服务端将拒绝删除。</p>
        </div>
      ),
      onOk: async () => {
        try {
          await deleteRole(role.id)
          message.success(`角色「${role.name}」已删除`)
          await queryClient.invalidateQueries({ queryKey: queryKeys.roles() })
        } catch (err) {
          message.error(extractErrorMessage(err, '删除角色失败，请确认无管理员绑定后重试'))
        }
      },
    })
  }

  const columns: ColumnsType<RoleOut> = [
    {
      title: '角色名称',
      dataIndex: 'name',
      width: 220,
      render: (name: string, r) => (
        <div className="flex flex-wrap items-center gap-1.5">
          <Shield className="h-3.5 w-3.5 shrink-0 text-[var(--sa-accent)]" aria-hidden="true" />
          <span className="font-medium text-[var(--sa-text)]">{name}</span>
          {r.is_system ? <Tag color="gold">系统内置</Tag> : null}
        </div>
      ),
    },
    {
      title: '角色编码',
      dataIndex: 'code',
      width: 190,
      render: (code: string) => (
        <div className="flex items-center gap-1">
          <span className="font-mono text-xs text-[var(--sa-text-secondary)]">{code}</span>
          <Button
            type="text"
            size="small"
            icon={<Copy className="h-3 w-3" aria-hidden="true" />}
            aria-label={`复制角色编码 ${code}`}
            onClick={() =>
              void copyTextToClipboard(code).then((ok) =>
                message[ok ? 'success' : 'warning'](ok ? '已复制角色编码' : '当前环境不支持自动复制'),
              )
            }
          />
        </div>
      ),
    },
    {
      title: '职责说明',
      dataIndex: 'description',
      width: 220,
      render: (v: string | undefined) => (
        <Tooltip title={v || undefined}>
          <span className="block max-w-48 truncate text-xs text-[var(--sa-text-secondary)]">{v || '—'}</span>
        </Tooltip>
      ),
    },
    {
      title: '绑定权限',
      dataIndex: 'permission_ids',
      width: 112,
      render: (ids: string[] | undefined) => (
        <Tag color="blue" className="tabular-nums">
          {formatInteger(ids?.length ?? 0)} 项
        </Tag>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 88,
      render: (s: RoleOut['status']) => (
        <Tag color={s === 'active' ? 'success' : 'default'}>{s === 'active' ? '启用' : '停用'}</Tag>
      ),
    },
    {
      title: '更新时间',
      dataIndex: 'updated_at',
      width: 168,
      render: (v: string) => (
        <span className="font-mono text-xs tabular-nums text-[var(--sa-text-secondary)]">{formatDateTime(v)}</span>
      ),
    },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 184,
      render: (_val: unknown, record) => (
        <PermissionGuard
          code="admin:rbac:role:write"
          fallback={<span className="text-xs text-[var(--sa-text-muted)]">仅只读</span>}
        >
          <div className="flex items-center gap-1">
            <Button
              type="link"
              size="small"
              icon={<Pencil className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => openDrawer(record)}
            >
              编辑与授权
            </Button>
            <Tooltip title={record.is_system ? '系统内置角色受保护，禁止删除' : undefined}>
              <Button
                type="link"
                size="small"
                danger
                disabled={record.is_system}
                icon={<Trash2 className="h-3.5 w-3.5" aria-hidden="true" />}
                onClick={() => handleDelete(record)}
              >
                删除
              </Button>
            </Tooltip>
          </div>
        </PermissionGuard>
      ),
    },
  ]

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Tag color="blue" className="tabular-nums">
            角色总数 {formatInteger(rolesQuery.data?.length ?? 0)}
          </Tag>
          <span className="text-xs text-[var(--sa-text-muted)]">按最小权限原则分配权限，系统内置角色禁止删除。</span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            loading={rolesQuery.isFetching}
            icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => void handleRefresh()}
          >
            刷新
          </Button>
          <PermissionGuard code="admin:rbac:role:write">
            <Button
              type="primary"
              icon={<Plus className="h-4 w-4" aria-hidden="true" />}
              onClick={() => openDrawer(null)}
            >
              新建角色
            </Button>
          </PermissionGuard>
        </div>
      </div>

      {rolesQuery.isError ? (
        <Alert
          type="error"
          showIcon
          message="角色列表加载失败"
          description={extractErrorMessage(rolesQuery.error, '请检查管理后台服务状态与角色只读权限')}
        />
      ) : null}

      <div className="min-w-0 overflow-x-auto">
        <Table<RoleOut>
          rowKey="id"
          size="middle"
          columns={columns}
          dataSource={rolesQuery.data ?? []}
          loading={rolesQuery.isPending || rolesQuery.isFetching}
          pagination={false}
          scroll={{ x: 1080 }}
          locale={{ emptyText: '暂无动态 RBAC 角色' }}
        />
      </div>

      <Drawer
        open={drawerTarget !== null}
        title={editingRole ? `编辑角色与授权 · ${editingRole.name}` : '新建角色并绑定权限'}
        width={560}
        maskClosable={!submitting}
        closable={!submitting}
        onClose={closeDrawer}
        destroyOnHidden
        footer={
          <div className="flex items-center justify-end gap-2">
            <Button disabled={submitting} onClick={closeDrawer}>
              取消
            </Button>
            <Button type="primary" loading={submitting} onClick={() => void handleSubmit()}>
              {editingRole ? '保存授权' : '确认创建'}
            </Button>
          </div>
        }
      >
        <div className="flex flex-col gap-4">
          <Form<RoleFormValues> form={form} layout="vertical" disabled={submitting}>
            <Form.Item label="角色编码" name="code" rules={editingRole ? undefined : CODE_RULES}>
              <Input
                className="font-mono"
                disabled={Boolean(editingRole)}
                placeholder="content_reviewer"
                maxLength={64}
              />
            </Form.Item>
            <Form.Item label="角色名称" name="name" rules={NAME_RULES}>
              <Input placeholder="例如：内容风控专员" maxLength={64} />
            </Form.Item>
            <Form.Item label="职责说明" name="description">
              <Input.TextArea rows={2} maxLength={500} showCount placeholder="说明该角色适用的管理职责范围" />
            </Form.Item>
            <Form.Item label="角色状态" name="status" rules={[{ required: true, message: '请选择角色状态' }]}>
              <Radio.Group optionType="button" buttonStyle="solid" options={STATUS_OPTIONS} />
            </Form.Item>
          </Form>

          <div className="flex flex-col gap-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold text-[var(--sa-text)]">权限树精确授权</span>
                <Tag color="blue" className="tabular-nums">
                  已选 {formatInteger(selectedPermissionIds.length)} / {formatInteger(permissionMeta.allIds.length)} 项
                </Tag>
              </div>
              <div className="flex items-center gap-1.5">
                <Button
                  size="small"
                  disabled={submitting || !permissionMeta.allIds.length}
                  onClick={() => setSelectedPermissionIds(permissionMeta.allIds)}
                >
                  全选
                </Button>
                <Button
                  size="small"
                  disabled={submitting || !selectedPermissionIds.length}
                  onClick={() => setSelectedPermissionIds([])}
                >
                  清空
                </Button>
                <Button
                  size="small"
                  disabled={!permissionMeta.parentIds.length}
                  onClick={() => setExpandedKeys(effectiveExpandedKeys.length ? [] : permissionMeta.parentIds)}
                >
                  {effectiveExpandedKeys.length ? '折叠' : '展开'}
                </Button>
              </div>
            </div>

            {permissionsQuery.isError ? (
              <Alert
                type="warning"
                showIcon
                message="权限树加载失败，提交将沿用当前已选权限集合"
                description={extractErrorMessage(permissionsQuery.error, '请确认具备权限目录只读权限')}
              />
            ) : permissionsQuery.isPending ? (
              <div className="rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] p-4">
                <Skeleton active paragraph={{ rows: 4 }} />
              </div>
            ) : (
              <div className="max-h-80 overflow-y-auto rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] p-3">
                <Tree
                  checkable
                  checkStrictly
                  selectable={false}
                  disabled={submitting}
                  treeData={permissionTreeData}
                  checkedKeys={{ checked: selectedPermissionIds, halfChecked: [] }}
                  expandedKeys={effectiveExpandedKeys}
                  onExpand={(keys) => setExpandedKeys(keys.map(String))}
                  onCheck={handleTreeCheck}
                />
              </div>
            )}
          </div>
        </div>
      </Drawer>
    </div>
  )
}
