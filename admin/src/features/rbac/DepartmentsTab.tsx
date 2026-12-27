import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Alert, App, Button, Form, Input, InputNumber, Modal, Radio, Table, Tag, Tooltip, TreeSelect } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { Building2, Copy, FolderPlus, Pencil, Plus, RefreshCw, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { PermissionGuard } from '@/components/auth/PermissionGuard'
import { createDepartment, deleteDepartment, fetchDepartments, updateDepartment } from '@/services/adminRbacApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatDateTime, formatInteger } from '@/utils/format'

type DepartmentNode = ApiSchema<'DepartmentNode'>

const CODE_RULE_RE = /^[A-Za-z0-9_:-]{1,64}$/

interface DepartmentFormValues {
  name: string
  code: string
  parent_id?: string | null
  sort_order: number
  status: 'active' | 'disabled'
}

interface DepartmentSelectOption {
  value: string
  title: string
  disabled?: boolean
  children?: DepartmentSelectOption[]
}

function normalizeDepartmentTree(nodes: DepartmentNode[]): DepartmentNode[] {
  return nodes.map((node) => ({
    ...node,
    children: node.children && node.children.length > 0 ? normalizeDepartmentTree(node.children) : undefined,
  }))
}

function collectDepartmentMeta(nodes: DepartmentNode[]): { total: number; expandableKeys: string[] } {
  let total = 0
  const expandableKeys: string[] = []
  const walk = (list: DepartmentNode[]) => {
    for (const item of list) {
      total += 1
      if (item.children?.length) {
        expandableKeys.push(item.id)
        walk(item.children)
      }
    }
  }
  walk(nodes)
  return { total, expandableKeys }
}

function collectSubtreeIds(root: DepartmentNode): Set<string> {
  const ids = new Set<string>()
  const walk = (node: DepartmentNode) => {
    ids.add(node.id)
    for (const child of node.children ?? []) walk(child)
  }
  walk(root)
  return ids
}

function toSelectOptions(nodes: DepartmentNode[], blockedIds: Set<string>): DepartmentSelectOption[] {
  return nodes.map((node) => ({
    value: node.id,
    title: `${node.name} (${node.code})`,
    disabled: blockedIds.has(node.id),
    children: node.children?.length ? toSelectOptions(node.children, blockedIds) : undefined,
  }))
}

/**
 * 组织部门嵌套树管理面板。
 * 自动清理空 `children` 消除叶节点冗余展开箭头，支持新建根/子部门、编辑及二次确认删除。
 */
export function DepartmentsTab() {
  const { message, modal } = App.useApp()
  const queryClient = useQueryClient()
  const [form] = Form.useForm<DepartmentFormValues>()

  const [modalOpen, setModalOpen] = useState(false)
  const [editingNode, setEditingNode] = useState<DepartmentNode | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [expandedRowKeys, setExpandedRowKeys] = useState<string[] | undefined>(undefined)

  const departmentsQuery = useQuery({
    queryKey: queryKeys.departments(),
    queryFn: ({ signal }) => fetchDepartments(signal),
  })

  const normalizedTree = useMemo(() => normalizeDepartmentTree(departmentsQuery.data ?? []), [departmentsQuery.data])
  const treeMeta = useMemo(() => collectDepartmentMeta(normalizedTree), [normalizedTree])
  const blockedParentIds = useMemo(
    () => (editingNode ? collectSubtreeIds(editingNode) : new Set<string>()),
    [editingNode],
  )
  const parentOptions = useMemo(
    () => toSelectOptions(normalizedTree, blockedParentIds),
    [normalizedTree, blockedParentIds],
  )
  const effectiveExpandedKeys = expandedRowKeys ?? treeMeta.expandableKeys

  const handleCopyCode = async (code: string) => {
    const ok = await copyTextToClipboard(code)
    message[ok ? 'success' : 'warning'](ok ? '已复制部门编码' : '当前环境不支持自动复制，请手动复制')
  }

  const handleRefresh = async () => {
    const res = await departmentsQuery.refetch()
    if (res.isError) {
      message.error(extractErrorMessage(res.error, '刷新组织部门树失败'))
      return
    }
    message.success('组织部门树已刷新')
  }

  const openModal = (node: DepartmentNode | null, presetParentId: string | null) => {
    setEditingNode(node)
    form.resetFields()
    form.setFieldsValue(
      node
        ? {
            name: node.name,
            code: node.code,
            parent_id: node.parent_id ?? null,
            sort_order: node.sort_order ?? 0,
            status: node.status,
          }
        : { name: '', code: '', parent_id: presetParentId, sort_order: 0, status: 'active' },
    )
    setModalOpen(true)
  }

  const closeModal = () => {
    if (submitting) return
    setModalOpen(false)
    setEditingNode(null)
    form.resetFields()
  }

  const handleSubmit = async () => {
    let values: DepartmentFormValues
    try {
      values = await form.validateFields()
    } catch {
      return
    }
    setSubmitting(true)
    try {
      if (editingNode) {
        await updateDepartment(editingNode.id, {
          name: values.name.trim(),
          parent_id: values.parent_id ?? null,
          sort_order: values.sort_order ?? 0,
          status: values.status,
        })
        message.success('部门信息已更新')
      } else {
        await createDepartment({
          name: values.name.trim(),
          code: values.code.trim(),
          parent_id: values.parent_id ?? null,
          sort_order: values.sort_order ?? 0,
          status: values.status,
        })
        message.success('部门创建成功')
      }
      setModalOpen(false)
      setEditingNode(null)
      form.resetFields()
      await queryClient.invalidateQueries({ queryKey: queryKeys.departments() })
    } catch (err) {
      message.error(extractErrorMessage(err, editingNode ? '更新部门失败' : '创建部门失败'))
    } finally {
      setSubmitting(false)
    }
  }

  const handleDelete = (node: DepartmentNode) => {
    const openConfirmDialog = modal.confirm
    openConfirmDialog({
      title: '确认删除组织部门',
      okText: '确认删除',
      cancelText: '取消',
      okButtonProps: { danger: true },
      content: (
        <div className="flex flex-col gap-1.5 pt-2 text-xs text-[var(--sa-text)]">
          <p className="m-0">
            即将删除部门 <span className="font-semibold">{node.name}</span>（编码：
            <span className="font-mono">{node.code}</span>）。
          </p>
          <p className="m-0 text-[var(--sa-text-muted)]">若存在下级子部门或已挂载管理员，服务端将拒绝删除。</p>
        </div>
      ),
      onOk: async () => {
        try {
          await deleteDepartment(node.id)
          message.success(`部门「${node.name}」已删除`)
          await queryClient.invalidateQueries({ queryKey: queryKeys.departments() })
        } catch (err) {
          message.error(extractErrorMessage(err, '删除部门失败，请先迁移子部门与归属管理员'))
        }
      },
    })
  }

  const columns: ColumnsType<DepartmentNode> = [
    {
      title: '部门名称',
      dataIndex: 'name',
      key: 'name',
      width: 240,
      render: (name: string) => (
        <span className="inline-flex items-center gap-1.5 font-medium text-[var(--sa-text)]">
          <Building2 className="h-3.5 w-3.5 shrink-0 text-[var(--sa-accent)]" aria-hidden="true" />
          <span>{name}</span>
        </span>
      ),
    },
    {
      title: '部门编码',
      dataIndex: 'code',
      key: 'code',
      width: 200,
      render: (code: string) => (
        <div className="flex items-center gap-1">
          <span className="font-mono text-xs text-[var(--sa-text-secondary)]">{code}</span>
          <Tooltip title="复制部门编码">
            <Button
              type="text"
              size="small"
              icon={<Copy className="h-3 w-3" aria-hidden="true" />}
              aria-label={`复制部门编码 ${code}`}
              onClick={() => void handleCopyCode(code)}
            />
          </Tooltip>
        </div>
      ),
    },
    {
      title: '排序权重',
      dataIndex: 'sort_order',
      key: 'sort_order',
      width: 100,
      align: 'right',
      render: (v: number | undefined) => (
        <span className="font-mono text-xs tabular-nums text-[var(--sa-text-secondary)]">{formatInteger(v ?? 0)}</span>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 96,
      render: (status: DepartmentNode['status']) => (
        <Tag color={status === 'active' ? 'success' : 'default'}>{status === 'active' ? '启用' : '停用'}</Tag>
      ),
    },
    {
      title: '更新时间',
      dataIndex: 'updated_at',
      key: 'updated_at',
      width: 176,
      render: (v: string) => (
        <span className="font-mono text-xs tabular-nums text-[var(--sa-text-secondary)]">{formatDateTime(v)}</span>
      ),
    },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 224,
      render: (_val: unknown, record) => (
        <PermissionGuard
          code="admin:rbac:department:write"
          fallback={<span className="text-xs text-[var(--sa-text-muted)]">仅只读</span>}
        >
          <div className="flex items-center gap-1">
            <Button
              type="link"
              size="small"
              icon={<FolderPlus className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => openModal(null, record.id)}
            >
              新增子部门
            </Button>
            <Button
              type="link"
              size="small"
              icon={<Pencil className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => openModal(record, record.parent_id ?? null)}
            >
              编辑
            </Button>
            <Button
              type="link"
              size="small"
              danger
              icon={<Trash2 className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => handleDelete(record)}
            >
              删除
            </Button>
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
            部门总数 {formatInteger(treeMeta.total)}
          </Tag>
          <span className="text-xs text-[var(--sa-text-muted)]">
            支持多级组织架构树维护，删除前须无子部门与归属管理员。
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {treeMeta.expandableKeys.length > 0 ? (
            <Button onClick={() => setExpandedRowKeys(effectiveExpandedKeys.length > 0 ? [] : treeMeta.expandableKeys)}>
              {effectiveExpandedKeys.length > 0 ? '全部折叠' : '全部展开'}
            </Button>
          ) : null}
          <Button
            loading={departmentsQuery.isFetching}
            icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => void handleRefresh()}
          >
            刷新
          </Button>
          <PermissionGuard code="admin:rbac:department:write">
            <Button
              type="primary"
              icon={<Plus className="h-4 w-4" aria-hidden="true" />}
              onClick={() => openModal(null, null)}
            >
              新建根部门
            </Button>
          </PermissionGuard>
        </div>
      </div>

      {departmentsQuery.isError ? (
        <Alert
          type="error"
          showIcon
          message="组织部门树加载失败"
          description={extractErrorMessage(departmentsQuery.error, '请检查管理后台服务状态与部门只读权限')}
        />
      ) : null}

      <div className="min-w-0 overflow-x-auto">
        <Table<DepartmentNode>
          rowKey="id"
          size="middle"
          columns={columns}
          dataSource={normalizedTree}
          loading={departmentsQuery.isPending || departmentsQuery.isFetching}
          pagination={false}
          scroll={{ x: 1020 }}
          expandable={{
            expandedRowKeys: effectiveExpandedKeys,
            onExpandedRowsChange: (keys) => setExpandedRowKeys(keys.map(String)),
          }}
          locale={{ emptyText: '暂无组织部门数据' }}
        />
      </div>

      <Modal
        open={modalOpen}
        title={editingNode ? `编辑部门 · ${editingNode.name}` : '新建组织部门'}
        width={520}
        confirmLoading={submitting}
        okText={editingNode ? '保存修改' : '确认创建'}
        cancelText="取消"
        maskClosable={!submitting}
        closable={!submitting}
        onCancel={closeModal}
        onOk={() => void handleSubmit()}
        destroyOnHidden
      >
        <Form<DepartmentFormValues> form={form} layout="vertical" disabled={submitting} className="pt-2">
          <Form.Item
            label="部门名称"
            name="name"
            rules={[
              { required: true, message: '请输入部门名称' },
              { max: 64, message: '部门名称不能超过 64 个字符' },
            ]}
          >
            <Input placeholder="例如：研发中心、内容风控组" maxLength={64} />
          </Form.Item>
          <Form.Item
            label="部门唯一编码"
            name="code"
            rules={
              editingNode
                ? undefined
                : [
                    { required: true, message: '请输入部门唯一编码' },
                    { pattern: CODE_RULE_RE, message: '编码仅支持 1-64 位字母、数字、下划线、冒号与连字符' },
                  ]
            }
          >
            <Input className="font-mono" disabled={Boolean(editingNode)} placeholder="例如：dept_eng" maxLength={64} />
          </Form.Item>
          <Form.Item label="上级部门" name="parent_id" extra="留空表示挂接为顶层根部门">
            <TreeSelect allowClear treeDefaultExpandAll placeholder="不选择则作为根部门" treeData={parentOptions} />
          </Form.Item>
          <Form.Item label="排序权重" name="sort_order" extra="数值越小同级展示越靠前">
            <InputNumber className="w-full font-mono tabular-nums" min={-10000} max={100000} precision={0} />
          </Form.Item>
          <Form.Item label="状态" name="status" rules={[{ required: true, message: '请选择部门状态' }]}>
            <Radio.Group optionType="button" buttonStyle="solid">
              <Radio value="active">启用</Radio>
              <Radio value="disabled">停用</Radio>
            </Radio.Group>
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}
