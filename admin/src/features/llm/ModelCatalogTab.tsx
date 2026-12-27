import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Alert, App, Button, Form, Input, InputNumber, Modal, Select, Switch, Table, Tag, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { Copy, Cpu, Pencil, Plus, RefreshCw, Search, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { PermissionGuard } from '@/components/auth/PermissionGuard'
import {
  createAdminLLMModel,
  deleteAdminLLMModel,
  fetchAdminLLMModels,
  updateAdminLLMModel,
} from '@/services/adminAiApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatDateTime, formatInteger } from '@/utils/format'

type ModelOut = ApiSchema<'AdminLLMModelOut'>
type ModelTier = ApiSchema<'ModelTier'>
type ModelFormValues = Omit<ApiSchema<'AdminLLMModelCreateRequest'>, 'default_preset_id'> & {
  default_preset_id?: string
}
type ModelFilterValues = { provider_id?: string; is_enabled?: boolean; is_public?: boolean }
export interface ModelCatalogTabProps {
  providers: ApiSchema<'AdminLLMProviderOut'>[]
}

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const PROVIDER_COLOR = { openai: 'blue', anthropic: 'purple', gemini: 'cyan', ollama: 'geekblue' } as const
const TIER_META: Record<ModelTier, { label: string; color: string }> = {
  free: { label: '免费档 (free)', color: 'green' },
  standard: { label: '标准档 (standard)', color: 'blue' },
  pro: { label: '旗舰档 (pro)', color: 'gold' },
  reasoning: { label: '推理档 (reasoning)', color: 'purple' },
}
const TIER_OPTIONS = (Object.keys(TIER_META) as ModelTier[]).map((v) => ({ value: v, label: TIER_META[v].label }))
const CURRENCY_OPTIONS = [
  { value: 'star', label: '星元 (star)' },
  { value: 'moon', label: '月华 (moon)' },
]
const ENABLED_OPTIONS = [
  { value: true, label: '已启用' },
  { value: false, label: '已停用' },
]
const PUBLIC_OPTIONS = [
  { value: true, label: 'C 端公开' },
  { value: false, label: '内部私有' },
]
const NUMERIC_FIELDS: Array<{ name: keyof ModelFormValues; label: string; min: number; max?: number }> = [
  { name: 'sort_order', label: '排序权重', min: 0, max: 100000 },
  { name: 'cost_per_turn', label: '单轮预冻结额度', min: 0 },
  { name: 'input_price_per_1k', label: '每千输入 Token 单价', min: 0 },
  { name: 'output_price_per_1k', label: '每千输出 Token 单价', min: 0 },
  { name: 'context_window', label: '最大上下文窗口', min: 1024 },
  { name: 'max_output_tokens', label: '单次最大生成 Token', min: 128 },
]
const SWITCH_FIELDS: Array<{ name: keyof ModelFormValues; label: string; on: string; off: string }> = [
  { name: 'is_enabled', label: '启用模型', on: '启用', off: '停用' },
  { name: 'is_public', label: 'C 端公开', on: '公开', off: '私有' },
  { name: 'supports_reasoning', label: '支持思考链', on: '支持', off: '否' },
  { name: 'supports_embedding', label: '支持向量化', on: '支持', off: '否' },
]
const DEFAULT_FORM: ModelFormValues = {
  provider_id: '',
  display_name: '',
  model_key: '',
  tier: 'standard',
  currency: 'star',
  cost_per_turn: 10,
  input_price_per_1k: 1,
  output_price_per_1k: 2,
  context_window: 32768,
  max_output_tokens: 4096,
  sort_order: 100,
  default_preset_id: '',
  supports_reasoning: false,
  supports_embedding: false,
  is_enabled: true,
  is_public: true,
}

const req = (msg: string) => [{ required: true, message: msg }]
const reqText = (msg: string) => [
  { required: true, message: msg },
  { max: 120, message: '最多 120 个字符' },
]
const validateUuid = (_r: unknown, val: string | undefined) =>
  !(val ?? '').trim() || UUID_PATTERN.test((val ?? '').trim())
    ? Promise.resolve()
    : Promise.reject(new Error('请输入合法的预设 UUID 或留空'))

function buildPayload(raw: ModelFormValues): ApiSchema<'AdminLLMModelCreateRequest'> {
  const v = { ...DEFAULT_FORM, ...raw }
  return {
    ...v,
    display_name: v.display_name.trim(),
    model_key: v.model_key.trim(),
    cost_per_turn: Math.trunc(v.cost_per_turn ?? 10),
    input_price_per_1k: Math.trunc(v.input_price_per_1k ?? 1),
    output_price_per_1k: Math.trunc(v.output_price_per_1k ?? 2),
    context_window: Math.trunc(v.context_window ?? 32768),
    max_output_tokens: Math.trunc(v.max_output_tokens ?? 4096),
    sort_order: Math.trunc(v.sort_order ?? 100),
    default_preset_id: (v.default_preset_id ?? '').trim() || null,
  }
}

/** 规范化 LLM 模型目录管理标签页，支持按渠道/启用/公开筛选及 RBAC 保护的模型增删改。 */
export function ModelCatalogTab({ providers }: ModelCatalogTabProps) {
  const { message, modal } = App.useApp()
  const queryClient = useQueryClient()
  const [filterForm] = Form.useForm<ModelFilterValues>()
  const [editForm] = Form.useForm<ModelFormValues>()

  const [filters, setFilters] = useState<ModelFilterValues>({})
  const [modalOpen, setModalOpen] = useState(false)
  const [editingModel, setEditingModel] = useState<ModelOut | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const queryParams = useMemo<ModelFilterValues>(
    () => ({
      ...(filters.provider_id ? { provider_id: filters.provider_id } : {}),
      ...(typeof filters.is_enabled === 'boolean' ? { is_enabled: filters.is_enabled } : {}),
      ...(typeof filters.is_public === 'boolean' ? { is_public: filters.is_public } : {}),
    }),
    [filters],
  )

  const modelsQuery = useQuery({
    queryKey: queryKeys.llmModels(queryParams),
    queryFn: ({ signal }) => fetchAdminLLMModels(queryParams, signal),
  })

  const providerOptions = useMemo(
    () => providers.map((p) => ({ value: p.id, label: `${p.name} (${p.provider_type})` })),
    [providers],
  )

  useEffect(() => {
    if (!modalOpen) return
    editForm.setFieldsValue(
      editingModel
        ? { ...DEFAULT_FORM, ...editingModel, default_preset_id: editingModel.default_preset_id ?? '' }
        : { ...DEFAULT_FORM, provider_id: providers[0]?.id ?? '' },
    )
  }, [modalOpen, editingModel, providers, editForm])

  const openModal = (model: ModelOut | null) => {
    setEditingModel(model)
    setModalOpen(true)
  }

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: queryKeys.llmModels() })
    void queryClient.invalidateQueries({ queryKey: queryKeys.llmProviders() })
  }

  const handleCopyKey = async (key: string) => {
    const ok = await copyTextToClipboard(key)
    message[ok ? 'success' : 'warning'](ok ? '已复制模型标识' : '当前环境不支持自动复制，请手动选择复制')
  }

  const handleSubmit = async () => {
    let values: ModelFormValues
    try {
      values = await editForm.validateFields()
    } catch {
      return
    }
    setSubmitting(true)
    try {
      const payload = buildPayload(values)
      const saved = editingModel
        ? await updateAdminLLMModel(editingModel.id, payload)
        : await createAdminLLMModel(payload)
      message.success(`模型「${saved.display_name}」${editingModel ? '已更新' : '已加入目录'}`)
      invalidateAll()
      setModalOpen(false)
      setEditingModel(null)
    } catch (err) {
      message.error(extractErrorMessage(err, editingModel ? '更新模型配置失败' : '新建模型失败'))
    } finally {
      setSubmitting(false)
    }
  }

  const handleDelete = (record: ModelOut) => {
    const openConfirmDialog = modal.confirm
    openConfirmDialog({
      title: `确认删除模型「${record.display_name}」？`,
      content: `上游标识 ${record.model_key} 将从规范化模型目录中移除并写入不可篡改审计日志，此操作不可撤销。`,
      okText: '确认删除',
      cancelText: '取消',
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await deleteAdminLLMModel(record.id)
          message.success(`模型「${record.display_name}」已删除`)
          invalidateAll()
        } catch (err) {
          message.error(extractErrorMessage(err, '删除模型失败'))
        }
      },
    })
  }

  const columns: ColumnsType<ModelOut> = [
    {
      title: '展示名称 / 上游标识',
      key: 'display_name',
      width: 228,
      render: (_v: unknown, r) => (
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="truncate text-xs font-medium text-[var(--sa-text)]">{r.display_name}</span>
          <div className="flex items-center gap-1">
            <Tooltip title={r.model_key}>
              <span className="max-w-44 truncate font-mono text-[11px] text-[var(--sa-text-muted)]">{r.model_key}</span>
            </Tooltip>
            <Button
              type="text"
              size="small"
              icon={<Copy className="h-3 w-3" />}
              aria-label={`复制模型标识 ${r.model_key}`}
              onClick={() => void handleCopyKey(r.model_key)}
            />
          </div>
        </div>
      ),
    },
    {
      title: '所属渠道',
      key: 'provider',
      width: 160,
      render: (_v: unknown, r) => (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="truncate text-xs text-[var(--sa-text)]">{r.provider_name || '—'}</span>
          {r.provider_type ? <Tag color={PROVIDER_COLOR[r.provider_type]}>{r.provider_type}</Tag> : null}
        </div>
      ),
    },
    {
      title: '档位与能力',
      dataIndex: 'tier',
      key: 'tier',
      width: 180,
      render: (tier: ModelTier, r) => (
        <div className="flex flex-wrap items-center gap-1">
          <Tag color={TIER_META[tier].color}>{TIER_META[tier].label}</Tag>
          {r.supports_reasoning ? <Tag color="magenta">思考链</Tag> : null}
          {r.supports_embedding ? <Tag color="geekblue">Embedding</Tag> : null}
        </div>
      ),
    },
    {
      title: '计费 / 窗口规格',
      key: 'pricing',
      width: 228,
      render: (_v: unknown, r) => (
        <div className="flex flex-col gap-0.5 font-mono text-xs tabular-nums">
          <div className="flex items-center gap-1.5">
            <Tag color={r.currency === 'star' ? 'gold' : 'purple'}>{r.currency === 'star' ? '星元' : '月华'}</Tag>
            <span>预冻结 {formatInteger(r.cost_per_turn)}</span>
            <span className="text-[11px] text-[var(--sa-text-muted)]">
              ({formatInteger(r.input_price_per_1k)}/{formatInteger(r.output_price_per_1k)}/1K)
            </span>
          </div>
          <span className="text-[11px] text-[var(--sa-text-muted)]">
            窗口 {formatInteger(r.context_window)} · 最大输出 {formatInteger(r.max_output_tokens)}
          </span>
        </div>
      ),
    },
    {
      title: '状态与更新时间',
      key: 'status',
      width: 184,
      render: (_v: unknown, r) => (
        <div className="flex flex-col gap-0.5">
          <div className="flex flex-wrap items-center gap-1">
            <Tag color={r.is_enabled ? 'green' : 'default'}>{r.is_enabled ? '已启用' : '已停用'}</Tag>
            <Tag color={r.is_public ? 'cyan' : 'orange'}>{r.is_public ? '公开' : '私有'}</Tag>
            <span className="font-mono text-[11px] tabular-nums text-[var(--sa-text-muted)]">#{r.sort_order}</span>
          </div>
          <span className="font-mono text-[11px] tabular-nums text-[var(--sa-text-muted)]">
            {formatDateTime(r.updated_at)}
          </span>
        </div>
      ),
    },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right',
      width: 132,
      render: (_v: unknown, r) => (
        <PermissionGuard
          code="admin:llm:write"
          fallback={<span className="text-xs text-[var(--sa-text-muted)]">—</span>}
        >
          <div className="flex items-center gap-1">
            <Button type="link" size="small" icon={<Pencil className="h-3.5 w-3.5" />} onClick={() => openModal(r)}>
              编辑
            </Button>
            <Button
              type="link"
              size="small"
              danger
              icon={<Trash2 className="h-3.5 w-3.5" />}
              onClick={() => handleDelete(r)}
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
      <div className="sa-card p-4">
        <Form<ModelFilterValues>
          form={filterForm}
          layout="vertical"
          onFinish={setFilters}
          className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4"
        >
          <Form.Item label="所属渠道" name="provider_id" className="mb-0">
            <Select allowClear placeholder="全部加密渠道" options={providerOptions} />
          </Form.Item>
          <Form.Item label="启用状态" name="is_enabled" className="mb-0">
            <Select allowClear placeholder="全部启用态" options={ENABLED_OPTIONS} />
          </Form.Item>
          <Form.Item label="C 端公开状态" name="is_public" className="mb-0">
            <Select allowClear placeholder="全部公开态" options={PUBLIC_OPTIONS} />
          </Form.Item>
          <div className="flex flex-wrap items-end gap-2">
            <Button type="primary" htmlType="submit" icon={<Search className="h-3.5 w-3.5" />}>
              筛选
            </Button>
            <Button
              onClick={() => {
                filterForm.resetFields()
                setFilters({})
              }}
            >
              重置
            </Button>
            <Button
              loading={modelsQuery.isFetching}
              icon={<RefreshCw className="h-3.5 w-3.5" />}
              onClick={() => void modelsQuery.refetch()}
            >
              刷新
            </Button>
            <PermissionGuard code="admin:llm:write">
              <Button type="primary" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => openModal(null)}>
                新建模型
              </Button>
            </PermissionGuard>
          </div>
        </Form>
      </div>

      <div className="sa-card flex min-w-0 flex-col gap-3 p-4">
        {modelsQuery.isError ? (
          <Alert
            type="error"
            showIcon
            message="规范化模型目录加载失败"
            description={extractErrorMessage(modelsQuery.error, '请检查后端服务及 admin:llm:read 权限')}
          />
        ) : null}
        <Table<ModelOut>
          rowKey="id"
          size="middle"
          columns={columns}
          dataSource={modelsQuery.data ?? []}
          loading={modelsQuery.isPending || modelsQuery.isFetching}
          scroll={{ x: 1120 }}
          pagination={{ pageSize: 20, showTotal: (total) => `共 ${formatInteger(total)} 个规范化模型` }}
        />
      </div>

      <Modal
        open={modalOpen}
        title={
          <div className="flex items-center gap-2">
            <Cpu className="h-4 w-4 text-[var(--sa-accent)]" />
            <span>{editingModel ? `编辑模型 · ${editingModel.display_name}` : '新建规范化模型'}</span>
          </div>
        }
        width={680}
        confirmLoading={submitting}
        okText={editingModel ? '保存模型' : '创建模型'}
        cancelText="取消"
        maskClosable={!submitting}
        closable={!submitting}
        onCancel={() => {
          if (!submitting) {
            setModalOpen(false)
            setEditingModel(null)
          }
        }}
        onOk={() => void handleSubmit()}
        destroyOnHidden
      >
        <Form<ModelFormValues> form={editForm} layout="vertical" disabled={submitting} className="pt-2">
          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
            <Form.Item label="所属加密渠道" name="provider_id" rules={req('请选择所属渠道')}>
              <Select placeholder="请选择已配置的 LLM 渠道" options={providerOptions} />
            </Form.Item>
            <Form.Item label="前端展示名称" name="display_name" rules={reqText('请输入前端展示名称')}>
              <Input placeholder="例如 GPT-4o 叙梦旗舰" />
            </Form.Item>
            <Form.Item label="上游真实模型标识 (model_key)" name="model_key" rules={reqText('请输入上游真实模型标识')}>
              <Input className="font-mono" placeholder="例如 gpt-4o-mini" />
            </Form.Item>
            <Form.Item label="模型档位" name="tier" rules={req('请选择模型档位')}>
              <Select options={TIER_OPTIONS} />
            </Form.Item>
            <Form.Item label="计费币种" name="currency" rules={req('请选择计费币种')}>
              <Select options={CURRENCY_OPTIONS} />
            </Form.Item>
            {NUMERIC_FIELDS.map((f) => (
              <Form.Item key={f.name} label={f.label} name={f.name} rules={req(`请输入${f.label}`)}>
                <InputNumber className="w-full font-mono tabular-nums" min={f.min} max={f.max} precision={0} />
              </Form.Item>
            ))}
            <Form.Item
              label="默认系统预设 ID（可选 UUID）"
              name="default_preset_id"
              rules={[{ validator: validateUuid }]}
            >
              <Input className="font-mono" placeholder="留空表示不绑定默认预设" allowClear />
            </Form.Item>
          </div>
          <div className="grid grid-cols-2 gap-x-4 md:grid-cols-4">
            {SWITCH_FIELDS.map((f) => (
              <Form.Item key={f.name} label={f.label} name={f.name} valuePropName="checked" className="mb-0">
                <Switch checkedChildren={f.on} unCheckedChildren={f.off} />
              </Form.Item>
            ))}
          </div>
        </Form>
      </Modal>
    </div>
  )
}
