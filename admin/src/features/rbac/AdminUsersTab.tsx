import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Alert, App, Button, Form, Input, Modal, Radio, Select, Switch, Table, Tag, TreeSelect } from 'antd'
import type { Rule } from 'antd/es/form'
import type { ColumnsType } from 'antd/es/table'
import { KeyRound, Pencil, RefreshCw, Search, UserPlus } from 'lucide-react'
import { useMemo, useState } from 'react'
import { PermissionGuard } from '@/components/auth/PermissionGuard'
import {
  createAdminUser,
  fetchAdminUsers,
  fetchDepartments,
  fetchRoles,
  resetAdminUserPassword,
  updateAdminUser,
} from '@/services/adminRbacApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { useAdminAuthStore } from '@/stores/adminAuthStore'
import type { ApiSchema } from '@/types/api'
import { formatDateTime, formatInteger } from '@/utils/format'

type AdminUserOut = ApiSchema<'AdminUserOut'>
type DepartmentNode = ApiSchema<'DepartmentNode'>
type StatusValue = 'active' | 'disabled'
type FilterState = { keyword?: string; status?: StatusValue; department_id?: string }
type DeptOption = { value: string; title: string; children?: DeptOption[] }
type ResetValues = { new_password: string; confirm_password: string }
type UserFormValues = Omit<ApiSchema<'AdminUserCreateRequest'>, 'password'> & { password?: string }

const ICONS = {
  edit: <Pencil className="h-3.5 w-3.5" aria-hidden="true" />,
  key: <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />,
  refresh: <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />,
  search: <Search className="h-3.5 w-3.5 text-[var(--sa-text-muted)]" aria-hidden="true" />,
  addUser: <UserPlus className="h-4 w-4" aria-hidden="true" />,
}
const PASSWORD_RULE_RE = /^(?=.*[A-Za-z])(?=.*\d).{8,72}$/
const RULES: Record<'username' | 'name' | 'email' | 'password' | 'confirm', Rule[]> = {
  username: [
    { required: true, message: '请输入登录名' },
    { pattern: /^[A-Za-z0-9_.-]{3,64}$/, message: '需 3-64 位字母、数字、下划线、点或连字符' },
  ],
  name: [
    { required: true, message: '请输入姓名' },
    { max: 64, message: '最多 64 字' },
  ],
  email: [
    { required: true, message: '请输入邮箱' },
    { type: 'email', message: '邮箱格式无效' },
  ],
  password: [
    { required: true, message: '请输入密码' },
    { pattern: PASSWORD_RULE_RE, message: '长度需为 8-72 位且同时包含字母与数字' },
  ],
  confirm: [
    { required: true, message: '请再次输入新密码' },
    ({ getFieldValue }) => ({
      validator: (_, v: string | undefined) =>
        !v || getFieldValue('new_password') === v ? Promise.resolve() : Promise.reject(new Error('两次密码不一致')),
    }),
  ],
}
const STATUS_OPTIONS = [
  { value: 'active' as const, label: '启用' },
  { value: 'disabled' as const, label: '停用' },
]

function toDeptOptions(nodes: DepartmentNode[]): DeptOption[] {
  return nodes.map((n) => ({
    value: n.id,
    title: `${n.name} (${n.code})`,
    children: n.children?.length ? toDeptOptions(n.children) : undefined,
  }))
}

const monoText = (v: string) => (
  <span className="font-mono text-xs tabular-nums text-[var(--sa-text-secondary)]">{v}</span>
)
const deptCell = (v: string | null | undefined) => (
  <span className="text-xs text-[var(--sa-text)]">{v || '未分配'}</span>
)
const statusCell = (s: StatusValue) => (
  <Tag color={s === 'active' ? 'success' : 'default'}>{s === 'active' ? '启用' : '停用'}</Tag>
)
const dateCell = (v: string | null | undefined) => monoText(formatDateTime(v))

function renderAdminIdentity(_name: string, r: AdminUserOut) {
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="font-medium text-[var(--sa-text)]">{r.display_name}</span>
        {r.is_super_admin ? <Tag color="red">超级管理员</Tag> : null}
      </div>
      <span className="truncate font-mono text-[11px] tabular-nums text-[var(--sa-text-muted)]">
        @{r.username} · v{r.token_version}
      </span>
    </div>
  )
}

function renderRoleTags(roles: AdminUserOut['roles']) {
  if (!roles?.length) return <span className="text-xs text-[var(--sa-text-muted)]">—</span>
  return (
    <div className="flex flex-wrap gap-1">
      {roles.map((r) => (
        <Tag key={r.id} color={r.is_system ? 'gold' : 'blue'}>
          {r.name}
        </Tag>
      ))}
    </div>
  )
}

/**
 * 后台管理员账号分页治理面板。
 * 支持关键字/状态/部门多维筛选、新建与编辑角色分配及强密码策略重置密码。
 */
export function AdminUsersTab() {
  const { message } = App.useApp()
  const queryClient = useQueryClient()
  const isSuperAdmin = useAdminAuthStore((s) => Boolean(s.profile?.is_super_admin))
  const canReadDepts = useAdminAuthStore((s) => s.hasPermission('admin:rbac:department:read'))
  const canReadRoles = useAdminAuthStore((s) => s.hasPermission('admin:rbac:role:read'))

  const [userForm] = Form.useForm<UserFormValues>()
  const [resetForm] = Form.useForm<ResetValues>()
  const [draft, setDraft] = useState<FilterState>({})
  const [applied, setApplied] = useState<FilterState>({})
  const [paging, setPaging] = useState({ page: 1, pageSize: 20 })
  const [modalTarget, setModalTarget] = useState<AdminUserOut | 'new' | null>(null)
  const [submittingUser, setSubmittingUser] = useState(false)
  const [resetTarget, setResetTarget] = useState<AdminUserOut | null>(null)
  const [submittingReset, setSubmittingReset] = useState(false)

  const editingUser = modalTarget && modalTarget !== 'new' ? modalTarget : null
  const queryParams = {
    page: paging.page,
    page_size: paging.pageSize,
    ...(applied.keyword?.trim() ? { keyword: applied.keyword.trim() } : {}),
    ...(applied.status ? { status: applied.status } : {}),
    ...(applied.department_id ? { department_id: applied.department_id } : {}),
  }

  const usersQuery = useQuery({
    queryKey: queryKeys.adminUsers(queryParams),
    queryFn: ({ signal }) => fetchAdminUsers(queryParams, signal),
  })
  const deptsQuery = useQuery({
    queryKey: queryKeys.departments(),
    queryFn: ({ signal }) => fetchDepartments(signal),
    enabled: canReadDepts,
  })
  const rolesQuery = useQuery({
    queryKey: queryKeys.roles(),
    queryFn: ({ signal }) => fetchRoles(signal),
    enabled: modalTarget !== null && canReadRoles,
  })

  const deptOptions = useMemo(() => toDeptOptions(deptsQuery.data ?? []), [deptsQuery.data])
  const roleOptions = useMemo(() => {
    const map = new Map<string, string>()
    for (const r of rolesQuery.data ?? []) map.set(r.id, `${r.name} (${r.code})`)
    for (const r of editingUser?.roles ?? []) if (!map.has(r.id)) map.set(r.id, `${r.name} (${r.code})`)
    return Array.from(map.entries()).map(([value, label]) => ({ value, label }))
  }, [rolesQuery.data, editingUser])

  const openUserModal = (record: AdminUserOut | null) => {
    setModalTarget(record ?? 'new')
    userForm.resetFields()
    userForm.setFieldsValue({
      username: record?.username ?? '',
      display_name: record?.display_name ?? '',
      email: record?.email ?? '',
      password: '',
      department_id: record?.department_id ?? null,
      role_ids: (record?.roles ?? []).map((r) => r.id),
      status: record?.status ?? 'active',
      is_super_admin: record?.is_super_admin ?? false,
    })
  }

  const openResetModal = (record: AdminUserOut) => {
    resetForm.resetFields()
    setResetTarget(record)
  }

  const applyFilters = () => {
    setPaging((p) => ({ ...p, page: 1 }))
    setApplied({ ...draft, keyword: draft.keyword?.trim() || undefined })
  }

  const resetFilters = () => {
    setDraft({})
    setApplied({})
    setPaging((p) => ({ ...p, page: 1 }))
  }

  const handleRefresh = async () => {
    const res = await usersQuery.refetch()
    message[res.isError ? 'error' : 'success'](
      res.isError ? extractErrorMessage(res.error, '刷新管理员列表失败') : '管理员账号列表已刷新',
    )
  }

  const handleUserSubmit = async () => {
    const v = await userForm.validateFields().catch(() => null)
    if (!v) return
    const base = {
      display_name: v.display_name.trim(),
      email: v.email.trim(),
      department_id: v.department_id ?? null,
      role_ids: v.role_ids ?? [],
      status: v.status ?? 'active',
    }
    setSubmittingUser(true)
    try {
      if (editingUser) {
        await updateAdminUser(editingUser.id, {
          ...base,
          ...(isSuperAdmin ? { is_super_admin: Boolean(v.is_super_admin) } : {}),
        })
      } else {
        await createAdminUser({
          ...base,
          username: v.username.trim(),
          password: v.password ?? '',
          is_super_admin: isSuperAdmin ? Boolean(v.is_super_admin) : false,
        })
      }
      message.success(editingUser ? '管理员资料与角色已更新' : '管理员账号创建成功')
      setModalTarget(null)
      await queryClient.invalidateQueries({ queryKey: queryKeys.adminUsers() })
    } catch (err) {
      message.error(extractErrorMessage(err, editingUser ? '更新管理员失败' : '创建管理员失败'))
    } finally {
      setSubmittingUser(false)
    }
  }

  const handleResetSubmit = async () => {
    if (!resetTarget) return
    const v = await resetForm.validateFields().catch(() => null)
    if (!v) return
    setSubmittingReset(true)
    try {
      await resetAdminUserPassword(resetTarget.id, { new_password: v.new_password })
      message.success(`已重置「${resetTarget.display_name}」密码并吊销历史会话`)
      setResetTarget(null)
      await queryClient.invalidateQueries({ queryKey: queryKeys.adminUsers() })
    } catch (err) {
      message.error(extractErrorMessage(err, '重置管理员密码失败'))
    } finally {
      setSubmittingReset(false)
    }
  }

  const columns: ColumnsType<AdminUserOut> = [
    { title: '管理员', dataIndex: 'display_name', width: 220, render: renderAdminIdentity },
    { title: '邮箱', dataIndex: 'email', width: 200, render: monoText },
    { title: '所属部门', dataIndex: 'department_name', width: 140, render: deptCell },
    { title: '绑定角色', dataIndex: 'roles', width: 200, render: renderRoleTags },
    { title: '状态', dataIndex: 'status', width: 84, render: statusCell },
    { title: '最近登录', dataIndex: 'last_login_at', width: 164, render: dateCell },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 164,
      render: (_val: unknown, record) => (
        <PermissionGuard
          code="admin:rbac:user:write"
          fallback={<span className="text-xs text-[var(--sa-text-muted)]">仅只读</span>}
        >
          <div className="flex items-center gap-1">
            <Button type="link" size="small" icon={ICONS.edit} onClick={() => openUserModal(record)}>
              编辑
            </Button>
            <Button type="link" size="small" danger icon={ICONS.key} onClick={() => openResetModal(record)}>
              重置密码
            </Button>
          </div>
        </PermissionGuard>
      ),
    },
  ]

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-1 flex-wrap items-center gap-2">
          <Input
            allowClear
            value={draft.keyword ?? ''}
            onChange={(e) => setDraft((p) => ({ ...p, keyword: e.target.value }))}
            onPressEnter={applyFilters}
            prefix={ICONS.search}
            placeholder="搜索登录名、姓名或邮箱"
            className="w-56"
          />
          <Select
            allowClear
            value={draft.status}
            onChange={(v) => setDraft((p) => ({ ...p, status: v }))}
            placeholder="全部状态"
            options={STATUS_OPTIONS}
            className="w-32"
          />
          {canReadDepts ? (
            <TreeSelect
              allowClear
              treeDefaultExpandAll
              value={draft.department_id}
              onChange={(v) => setDraft((p) => ({ ...p, department_id: v }))}
              placeholder="按部门筛选"
              treeData={deptOptions}
              className="w-48"
            />
          ) : null}
          <Button type="primary" onClick={applyFilters}>
            查询
          </Button>
          <Button onClick={resetFilters}>重置</Button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button loading={usersQuery.isFetching} icon={ICONS.refresh} onClick={() => void handleRefresh()}>
            刷新
          </Button>
          <PermissionGuard code="admin:rbac:user:write">
            <Button type="primary" icon={ICONS.addUser} onClick={() => openUserModal(null)}>
              新建管理员
            </Button>
          </PermissionGuard>
        </div>
      </div>

      {usersQuery.isError ? (
        <Alert
          type="error"
          showIcon
          message="管理员账号列表加载失败"
          description={extractErrorMessage(usersQuery.error, '请检查服务状态与管理员只读权限')}
        />
      ) : null}

      <div className="min-w-0 overflow-x-auto">
        <Table<AdminUserOut>
          rowKey="id"
          size="middle"
          columns={columns}
          dataSource={usersQuery.data?.items ?? []}
          loading={usersQuery.isPending || usersQuery.isFetching}
          scroll={{ x: 1160 }}
          pagination={{
            current: paging.page,
            pageSize: paging.pageSize,
            total: usersQuery.data?.total ?? 0,
            showSizeChanger: true,
            pageSizeOptions: ['20', '50', '100'],
            showTotal: (total) => `共 ${formatInteger(total)} 名管理员`,
            onChange: (nextPage, nextSize) =>
              setPaging((p) => ({ page: nextSize !== p.pageSize ? 1 : nextPage, pageSize: nextSize })),
          }}
        />
      </div>

      <Modal
        open={modalTarget !== null}
        title={editingUser ? `编辑管理员 · ${editingUser.display_name}` : '新建后台管理员'}
        width={520}
        confirmLoading={submittingUser}
        okText={editingUser ? '保存修改' : '确认创建'}
        destroyOnHidden
        onCancel={() => !submittingUser && setModalTarget(null)}
        onOk={() => void handleUserSubmit()}
      >
        <Form<UserFormValues> form={userForm} layout="vertical" disabled={submittingUser} className="pt-2">
          <Form.Item label="登录名" name="username" rules={editingUser ? undefined : RULES.username}>
            <Input className="font-mono" disabled={Boolean(editingUser)} placeholder="ops_reviewer" />
          </Form.Item>
          <Form.Item label="展示姓名" name="display_name" rules={RULES.name}>
            <Input placeholder="内容风控专员" maxLength={64} />
          </Form.Item>
          <Form.Item label="联系邮箱" name="email" rules={RULES.email}>
            <Input className="font-mono" placeholder="admin@example.com" />
          </Form.Item>
          {!editingUser ? (
            <Form.Item label="初始登录密码" name="password" rules={RULES.password}>
              <Input.Password placeholder="8-72 位且同时包含字母与数字" />
            </Form.Item>
          ) : null}
          <Form.Item label="所属部门" name="department_id">
            <TreeSelect allowClear treeDefaultExpandAll placeholder="可选：分配组织部门" treeData={deptOptions} />
          </Form.Item>
          <Form.Item label="绑定角色" name="role_ids">
            <Select
              mode="multiple"
              allowClear
              loading={rolesQuery.isFetching}
              placeholder="请选择 RBAC 角色"
              options={roleOptions}
            />
          </Form.Item>
          <Form.Item label="账号状态" name="status" rules={[{ required: true, message: '请选择账号状态' }]}>
            <Radio.Group optionType="button" buttonStyle="solid" options={STATUS_OPTIONS} />
          </Form.Item>
          <Form.Item
            label="超级管理员"
            name="is_super_admin"
            valuePropName="checked"
            extra={isSuperAdmin ? '豁免全量权限校验，请谨慎授予' : '仅超管可变更'}
          >
            <Switch disabled={!isSuperAdmin} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        open={Boolean(resetTarget)}
        title="重置管理员登录密码"
        width={460}
        confirmLoading={submittingReset}
        okText="确认重置密码"
        okButtonProps={{ danger: true }}
        destroyOnHidden
        onCancel={() => !submittingReset && setResetTarget(null)}
        onOk={() => void handleResetSubmit()}
      >
        <div className="flex flex-col gap-3 pt-2">
          {resetTarget ? (
            <Alert
              type="warning"
              showIcon
              message={`目标：${resetTarget.display_name} (@${resetTarget.username})，重置后将吊销全部历史会话`}
            />
          ) : null}
          <Form<ResetValues> form={resetForm} layout="vertical" disabled={submittingReset}>
            <Form.Item label="新密码" name="new_password" rules={RULES.password}>
              <Input.Password placeholder="8-72 位且同时包含字母与数字" />
            </Form.Item>
            <Form.Item label="确认新密码" name="confirm_password" dependencies={['new_password']} rules={RULES.confirm}>
              <Input.Password placeholder="请再次确认新密码" />
            </Form.Item>
          </Form>
        </div>
      </Modal>
    </div>
  )
}
