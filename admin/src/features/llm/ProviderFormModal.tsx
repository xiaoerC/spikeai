import { Alert, App, Form, Input, InputNumber, Modal, Select, Switch } from 'antd'
import { KeyRound, ShieldCheck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { createAdminLLMProvider, updateAdminLLMProvider } from '@/services/adminAiApi'
import { extractErrorMessage } from '@/services/http'
import type { ApiSchema } from '@/types/api'

type ProviderType = ApiSchema<'ProviderType'>

interface ProviderFormValues {
  name: string
  provider_type: ProviderType
  base_url: string
  api_key?: string
  clear_api_key?: boolean
  custom_headers_text?: string
  timeout_seconds: number
  priority: number
  allow_local_ollama: boolean
  is_active: boolean
}

export interface ProviderFormModalProps {
  open: boolean
  provider: ApiSchema<'AdminLLMProviderOut'> | null
  onClose: () => void
  onSuccess: (saved: ApiSchema<'AdminLLMProviderOut'>) => void
}

const PROVIDER_TYPE_OPTIONS: Array<{ value: ProviderType; label: string }> = [
  { value: 'openai', label: 'OpenAI 兼容协议 (openai)' },
  { value: 'anthropic', label: 'Anthropic Messages (anthropic)' },
  { value: 'gemini', label: 'Google Gemini (gemini)' },
  { value: 'ollama', label: 'Ollama 本地协议 (ollama)' },
]

function parseCustomHeadersJson(rawText: string | undefined): Record<string, string> {
  const trimmed = (rawText ?? '').trim()
  if (!trimmed) return {}
  let parsed: unknown
  try {
    parsed = JSON.parse(trimmed)
  } catch {
    throw new Error('自定义请求头必须为合法 JSON 对象，例如 {"X-Org": "naro"}')
  }
  if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
    throw new Error('自定义请求头必须为扁平 JSON 键值对对象')
  }
  const result: Record<string, string> = {}
  for (const [key, value] of Object.entries(parsed)) {
    const cleanKey = key.trim()
    if (!cleanKey) {
      throw new Error('自定义请求头的键名不能为空')
    }
    if (typeof value !== 'string') {
      throw new Error(`自定义请求头 "${cleanKey}" 的值必须为字符串类型`)
    }
    result[cleanKey] = value
  }
  return result
}

function serializeHeaders(headers: Record<string, unknown> | undefined): string {
  if (!headers || Object.keys(headers).length === 0) return ''
  return JSON.stringify(headers, null, 2)
}

/**
 * 加密 LLM 渠道新增与编辑弹窗。
 * 严格遵循 API Key 只写不回显红线：编辑态仅展示脱敏掩码，密码框默认留空表示保留原密文不变。
 */
export function ProviderFormModal({ open, provider, onClose, onSuccess }: ProviderFormModalProps) {
  const { message } = App.useApp()
  const [form] = Form.useForm<ProviderFormValues>()
  const [submitting, setSubmitting] = useState(false)

  const isEdit = provider !== null
  const clearApiKeyChecked = Form.useWatch('clear_api_key', form) ?? false
  const selectedProviderType = Form.useWatch('provider_type', form)

  useEffect(() => {
    if (!open) return
    if (provider) {
      form.setFieldsValue({
        name: provider.name,
        provider_type: provider.provider_type,
        base_url: provider.base_url,
        api_key: '',
        clear_api_key: false,
        custom_headers_text: serializeHeaders(provider.custom_headers_json),
        timeout_seconds: provider.timeout_seconds,
        priority: provider.priority,
        allow_local_ollama: provider.allow_local_ollama,
        is_active: provider.is_active,
      })
      return
    }
    form.resetFields()
    form.setFieldsValue({
      provider_type: 'openai',
      api_key: '',
      clear_api_key: false,
      custom_headers_text: '',
      timeout_seconds: 60,
      priority: 100,
      allow_local_ollama: false,
      is_active: true,
    })
  }, [open, provider, form])

  useEffect(() => {
    if (open && clearApiKeyChecked) {
      form.setFieldValue('api_key', '')
    }
  }, [open, clearApiKeyChecked, form])

  const handleSubmit = async () => {
    let values: ProviderFormValues
    try {
      values = await form.validateFields()
    } catch {
      return
    }

    let customHeaders: Record<string, string>
    try {
      customHeaders = parseCustomHeadersJson(values.custom_headers_text)
    } catch (err) {
      message.error(extractErrorMessage(err, '自定义请求头 JSON 校验失败'))
      return
    }

    setSubmitting(true)
    try {
      if (isEdit && provider) {
        const trimmedKey = (values.api_key ?? '').trim()
        const shouldClearKey = Boolean(values.clear_api_key)
        const payload: ApiSchema<'AdminLLMProviderUpdateRequest'> = {
          name: values.name.trim(),
          provider_type: values.provider_type,
          base_url: values.base_url.trim(),
          api_key: shouldClearKey ? null : trimmedKey ? trimmedKey : null,
          clear_api_key: shouldClearKey,
          custom_headers_json: customHeaders,
          timeout_seconds: Math.trunc(values.timeout_seconds),
          priority: Math.trunc(values.priority),
          allow_local_ollama: Boolean(values.allow_local_ollama),
          is_active: Boolean(values.is_active),
        }
        const updated = await updateAdminLLMProvider(provider.id, payload)
        message.success(`渠道「${updated.name}」配置已更新`)
        form.resetFields()
        onSuccess(updated)
        onClose()
      } else {
        const trimmedKey = (values.api_key ?? '').trim()
        const payload: ApiSchema<'AdminLLMProviderCreateRequest'> = {
          name: values.name.trim(),
          provider_type: values.provider_type,
          base_url: values.base_url.trim(),
          api_key: trimmedKey,
          custom_headers_json: customHeaders,
          timeout_seconds: Math.trunc(values.timeout_seconds),
          priority: Math.trunc(values.priority),
          allow_local_ollama: Boolean(values.allow_local_ollama),
          is_active: Boolean(values.is_active),
        }
        const created = await createAdminLLMProvider(payload)
        message.success(`渠道「${created.name}」已加密创建`)
        form.resetFields()
        onSuccess(created)
        onClose()
      }
    } catch (err) {
      message.error(extractErrorMessage(err, isEdit ? '更新模型渠道失败' : '创建模型渠道失败'))
    } finally {
      setSubmitting(false)
    }
  }

  const handleCancel = () => {
    if (submitting) return
    form.resetFields()
    onClose()
  }

  return (
    <Modal
      open={open}
      title={
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
          <span>{isEdit ? `编辑加密渠道 · ${provider.name}` : '新建加密 LLM 渠道'}</span>
        </div>
      }
      width={640}
      confirmLoading={submitting}
      okText={isEdit ? '保存更新' : '创建渠道'}
      cancelText="取消"
      maskClosable={!submitting}
      closable={!submitting}
      onCancel={handleCancel}
      onOk={() => {
        void handleSubmit()
      }}
      destroyOnHidden
    >
      <div className="flex flex-col gap-4 pt-2">
        <Alert
          type="warning"
          showIcon
          message="SSRF 与密钥安全契约"
          description="上游基址强制经后端 SSRF network_guard 校验，阻断私网、回环及云元数据网段；API Key 经 MultiFernet 加密存储，前端永不回显或缓存明文。"
        />

        {isEdit && provider ? (
          <div className="flex items-center justify-between gap-3 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-3 py-2.5">
            <div className="flex min-w-0 items-center gap-2">
              <KeyRound className="h-4 w-4 shrink-0 text-[var(--sa-accent)]" aria-hidden="true" />
              <span className="text-xs text-[var(--sa-text-muted)]">当前已存密钥掩码</span>
            </div>
            <span className="font-mono text-xs font-medium text-[var(--sa-text)]" data-testid="provider-masked-key">
              {provider.has_api_key ? provider.api_key_masked || '已加密存储（不可回显）' : '尚未配置 API Key'}
            </span>
          </div>
        ) : null}

        <Form<ProviderFormValues> form={form} layout="vertical" disabled={submitting}>
          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
            <Form.Item
              label="渠道名称"
              name="name"
              rules={[
                { required: true, message: '请输入渠道唯一标识名称' },
                { max: 100, message: '渠道名称不能超过 100 个字符' },
              ]}
            >
              <Input placeholder="例如 openai-primary" allowClear />
            </Form.Item>

            <Form.Item
              label="协议类型"
              name="provider_type"
              rules={[{ required: true, message: '请选择渠道协议类型' }]}
            >
              <Select options={PROVIDER_TYPE_OPTIONS} />
            </Form.Item>
          </div>

          <Form.Item
            label="上游接口基址 (Base URL)"
            name="base_url"
            extra="提交与探活均受后端 SSRF network_guard 校验；非白名单本地 Ollama 严禁填写内网或回环地址。"
            rules={[
              { required: true, message: '请输入上游接口基址' },
              { max: 500, message: '接口基址不能超过 500 个字符' },
              {
                validator(_, value: string | undefined) {
                  const trimmed = (value ?? '').trim()
                  if (!trimmed || /^https?:\/\/.+/i.test(trimmed)) {
                    return Promise.resolve()
                  }
                  return Promise.reject(new Error('基址必须以 http:// 或 https:// 开头'))
                },
              },
            ]}
          >
            <Input className="font-mono" placeholder="https://api.openai.com/v1" allowClear />
          </Form.Item>

          <Form.Item
            label={isEdit ? '新 API Key（留空保持现有密文不变）' : 'API Key（加密落库）'}
            name="api_key"
            rules={[{ max: 2048, message: 'API Key 长度不能超过 2048 个字符' }]}
            extra={
              isEdit
                ? '留空保持现有密文不变；仅在需要更换凭据时输入新密钥。'
                : '明文仅单向提交至后端经 MultiFernet 加密落库，列表与编辑页均不回显。'
            }
          >
            <Input.Password
              className="font-mono"
              autoComplete="new-password"
              disabled={submitting || clearApiKeyChecked}
              placeholder={isEdit ? '留空保持现有密文不变' : '请输入上游 API Key（Ollama 可留空）'}
            />
          </Form.Item>

          {isEdit ? (
            <Form.Item
              label="清空已存密钥"
              name="clear_api_key"
              valuePropName="checked"
              extra="开启后将显式移除数据库内已加密存储的 API Key。"
            >
              <Switch checkedChildren="清空密文" unCheckedChildren="保留密文" />
            </Form.Item>
          ) : null}

          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
            <Form.Item label="路由优先级权重" name="priority" rules={[{ required: true, message: '请输入优先级权重' }]}>
              <InputNumber className="w-full font-mono tabular-nums" min={0} max={10000} precision={0} />
            </Form.Item>

            <Form.Item
              label="上游超时秒数 (5-300s)"
              name="timeout_seconds"
              rules={[{ required: true, message: '请输入超时秒数' }]}
            >
              <InputNumber className="w-full font-mono tabular-nums" min={5} max={300} precision={0} />
            </Form.Item>
          </div>

          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
            <Form.Item label="渠道启用状态" name="is_active" valuePropName="checked">
              <Switch checkedChildren="启用" unCheckedChildren="停用" />
            </Form.Item>

            <Form.Item
              label="允许受控本地 Ollama 白名单"
              name="allow_local_ollama"
              valuePropName="checked"
              extra={selectedProviderType === 'ollama' ? '仅对本地受控部署的 Ollama 放行回环访问。' : undefined}
            >
              <Switch checkedChildren="允许" unCheckedChildren="禁止" />
            </Form.Item>
          </div>

          <Form.Item
            label="自定义请求头 (JSON 键值对象)"
            name="custom_headers_text"
            rules={[
              {
                validator(_, value: string | undefined) {
                  try {
                    parseCustomHeadersJson(value)
                    return Promise.resolve()
                  } catch (err) {
                    return Promise.reject(new Error(extractErrorMessage(err, '自定义请求头 JSON 格式错误')))
                  }
                },
              },
            ]}
          >
            <Input.TextArea
              rows={3}
              className="font-mono text-xs"
              placeholder='可选，例如 {"X-Custom-Source": "spikeai-admin"}'
            />
          </Form.Item>
        </Form>
      </div>
    </Modal>
  )
}
