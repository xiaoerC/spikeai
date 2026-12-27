import { App, Form, Input, InputNumber, Modal, Switch } from 'antd'
import { SlidersHorizontal } from 'lucide-react'
import { useEffect, useState } from 'react'
import { createAdminTavernPreset, updateAdminTavernPreset } from '@/services/adminAiApi'
import { extractErrorMessage } from '@/services/http'
import type { ApiSchema } from '@/types/api'

type JsonObject = Record<string, unknown>

interface PresetFormValues {
  name: string
  description?: string
  is_active: boolean
  is_default: boolean
  temperature?: number | null
  top_p?: number | null
  max_tokens?: number | null
  prompts_json_text: string
  prompt_order_json_text: string
  regex_scripts_json_text: string
}

export interface PresetFormModalProps {
  open: boolean
  preset: ApiSchema<'AdminTavernPresetOut'> | null
  onClose: () => void
  onSuccess: (saved: ApiSchema<'AdminTavernPresetOut'>) => void
}

function readNumericParam(record: JsonObject | undefined, key: string): number | undefined {
  if (!record) return undefined
  const value = record[key]
  return typeof value === 'number' && Number.isFinite(value) ? value : undefined
}

function formatJsonArray(value: JsonObject[] | undefined): string {
  return JSON.stringify(value ?? [], null, 2)
}

function parseJsonObjectArray(rawText: string, fieldLabel: string): JsonObject[] {
  const trimmed = rawText.trim()
  if (!trimmed) return []
  let parsed: unknown
  try {
    parsed = JSON.parse(trimmed)
  } catch {
    throw new Error(`${fieldLabel} 不是合法的 JSON 格式，请检查括号与引号`)
  }
  if (!Array.isArray(parsed)) {
    throw new Error(`${fieldLabel} 必须为 JSON 数组（例如 []）`)
  }
  const normalized: JsonObject[] = []
  for (let index = 0; index < parsed.length; index += 1) {
    const item = parsed[index]
    if (typeof item !== 'object' || item === null || Array.isArray(item)) {
      throw new Error(`${fieldLabel} 第 ${index + 1} 项必须为 JSON 对象`)
    }
    normalized.push(item as JsonObject)
  }
  return normalized
}

/**
 * 系统级酒馆预设新建与编辑弹窗。
 * 支持采样参数与提示词槽位、槽位排序、正则脚本 JSON 严格解析校验，失败时保留表单输入不关闭弹窗。
 */
export function PresetFormModal({ open, preset, onClose, onSuccess }: PresetFormModalProps) {
  const { message } = App.useApp()
  const [form] = Form.useForm<PresetFormValues>()
  const [submitting, setSubmitting] = useState(false)

  const isEdit = preset !== null

  useEffect(() => {
    if (!open) return
    if (preset) {
      form.setFieldsValue({
        name: preset.name,
        description: preset.description ?? '',
        is_active: preset.is_active,
        is_default: preset.is_default,
        temperature: readNumericParam(preset.sampling_params_json, 'temperature'),
        top_p: readNumericParam(preset.sampling_params_json, 'top_p'),
        max_tokens: readNumericParam(preset.sampling_params_json, 'max_tokens'),
        prompts_json_text: formatJsonArray(preset.prompts_json),
        prompt_order_json_text: formatJsonArray(preset.prompt_order_json),
        regex_scripts_json_text: formatJsonArray(preset.regex_scripts_json),
      })
      return
    }
    form.resetFields()
    form.setFieldsValue({
      description: '',
      is_active: true,
      is_default: false,
      temperature: 0.85,
      top_p: 0.95,
      max_tokens: 2048,
      prompts_json_text: '[]',
      prompt_order_json_text: '[]',
      regex_scripts_json_text: '[]',
    })
  }, [open, preset, form])

  const handleSubmit = async () => {
    let values: PresetFormValues
    try {
      values = await form.validateFields()
    } catch {
      return
    }

    let promptsJson: JsonObject[]
    let promptOrderJson: JsonObject[]
    let regexScriptsJson: JsonObject[]
    try {
      promptsJson = parseJsonObjectArray(values.prompts_json_text, '提示词槽位 (prompts_json)')
      promptOrderJson = parseJsonObjectArray(values.prompt_order_json_text, '槽位顺序 (prompt_order_json)')
      regexScriptsJson = parseJsonObjectArray(values.regex_scripts_json_text, '正则脚本 (regex_scripts_json)')
    } catch (err) {
      message.error(extractErrorMessage(err, 'JSON 字段解析失败，请修正后重新提交'))
      return
    }

    const samplingParams: JsonObject = {
      ...(preset?.sampling_params_json ?? {}),
    }
    if (typeof values.temperature === 'number' && Number.isFinite(values.temperature)) {
      samplingParams.temperature = values.temperature
    } else {
      delete samplingParams.temperature
    }
    if (typeof values.top_p === 'number' && Number.isFinite(values.top_p)) {
      samplingParams.top_p = values.top_p
    } else {
      delete samplingParams.top_p
    }
    if (typeof values.max_tokens === 'number' && Number.isFinite(values.max_tokens)) {
      samplingParams.max_tokens = Math.trunc(values.max_tokens)
    } else {
      delete samplingParams.max_tokens
    }

    setSubmitting(true)
    try {
      if (isEdit && preset) {
        const payload: ApiSchema<'AdminTavernPresetUpdateRequest'> = {
          name: values.name.trim(),
          description: values.description ?? '',
          is_active: Boolean(values.is_active),
          is_default: Boolean(values.is_default),
          sampling_params_json: samplingParams,
          prompts_json: promptsJson,
          prompt_order_json: promptOrderJson,
          regex_scripts_json: regexScriptsJson,
          formatting_json: preset.formatting_json ?? {},
        }
        const saved = await updateAdminTavernPreset(preset.id, payload)
        message.success(`系统预设「${saved.name}」已更新至 v${saved.version}`)
        form.resetFields()
        onSuccess(saved)
        onClose()
      } else {
        const payload: ApiSchema<'AdminTavernPresetCreateRequest'> = {
          name: values.name.trim(),
          description: values.description ?? '',
          is_active: Boolean(values.is_active),
          is_default: Boolean(values.is_default),
          sampling_params_json: samplingParams,
          prompts_json: promptsJson,
          prompt_order_json: promptOrderJson,
          regex_scripts_json: regexScriptsJson,
          formatting_json: {},
        }
        const created = await createAdminTavernPreset(payload)
        message.success(`系统预设「${created.name}」已创建`)
        form.resetFields()
        onSuccess(created)
        onClose()
      }
    } catch (err) {
      message.error(extractErrorMessage(err, isEdit ? '更新系统酒馆预设失败' : '创建系统酒馆预设失败'))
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
          <SlidersHorizontal className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
          <span>{isEdit ? `编辑系统预设 · ${preset.name} (v${preset.version})` : '新建系统级酒馆预设'}</span>
        </div>
      }
      width={720}
      confirmLoading={submitting}
      okText={isEdit ? '保存并递增版本' : '创建预设'}
      cancelText="取消"
      maskClosable={!submitting}
      closable={!submitting}
      onCancel={handleCancel}
      onOk={() => {
        void handleSubmit()
      }}
      destroyOnHidden
    >
      <Form<PresetFormValues> form={form} layout="vertical" disabled={submitting} className="pt-2">
        <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <Form.Item
            label="预设名称"
            name="name"
            rules={[
              { required: true, message: '请输入系统预设名称' },
              { max: 120, message: '预设名称不能超过 120 个字符' },
            ]}
          >
            <Input placeholder="例如 叙梦沉浸默认预设" allowClear />
          </Form.Item>

          <div className="grid grid-cols-2 gap-x-4">
            <Form.Item label="启用状态" name="is_active" valuePropName="checked">
              <Switch checkedChildren="启用" unCheckedChildren="停用" />
            </Form.Item>
            <Form.Item label="系统默认预设" name="is_default" valuePropName="checked">
              <Switch checkedChildren="默认" unCheckedChildren="常规" />
            </Form.Item>
          </div>
        </div>

        <Form.Item label="用途说明" name="description" rules={[{ max: 2000, message: '说明不能超过 2000 个字符' }]}>
          <Input.TextArea rows={2} maxLength={2000} showCount placeholder="描述该系统预设适用的题材风格与对话约束" />
        </Form.Item>

        <div className="grid grid-cols-1 gap-x-4 md:grid-cols-3">
          <Form.Item label="采样温度 (temperature)" name="temperature">
            <InputNumber className="w-full font-mono tabular-nums" min={0} max={2} step={0.05} precision={2} />
          </Form.Item>
          <Form.Item label="核采样阈值 (top_p)" name="top_p">
            <InputNumber className="w-full font-mono tabular-nums" min={0} max={1} step={0.05} precision={2} />
          </Form.Item>
          <Form.Item label="最大输出 (max_tokens)" name="max_tokens">
            <InputNumber className="w-full font-mono tabular-nums" min={16} max={65536} step={64} precision={0} />
          </Form.Item>
        </div>

        <Form.Item
          label="提示词槽位数组 (prompts_json)"
          name="prompts_json_text"
          rules={[
            {
              validator(_, value: string | undefined) {
                try {
                  parseJsonObjectArray(value ?? '', '提示词槽位 (prompts_json)')
                  return Promise.resolve()
                } catch (err) {
                  return Promise.reject(new Error(extractErrorMessage(err, 'prompts_json 格式错误')))
                }
              },
            },
          ]}
        >
          <Input.TextArea
            rows={4}
            className="font-mono text-xs"
            placeholder='[{"identifier": "main", "role": "system", "content": "..."}]'
          />
        </Form.Item>

        <Form.Item
          label="槽位顺序数组 (prompt_order_json)"
          name="prompt_order_json_text"
          rules={[
            {
              validator(_, value: string | undefined) {
                try {
                  parseJsonObjectArray(value ?? '', '槽位顺序 (prompt_order_json)')
                  return Promise.resolve()
                } catch (err) {
                  return Promise.reject(new Error(extractErrorMessage(err, 'prompt_order_json 格式错误')))
                }
              },
            },
          ]}
        >
          <Input.TextArea
            rows={3}
            className="font-mono text-xs"
            placeholder='[{"identifier": "main", "enabled": true}]'
          />
        </Form.Item>

        <Form.Item
          label="正则脚本数组 (regex_scripts_json)"
          name="regex_scripts_json_text"
          className="mb-0"
          rules={[
            {
              validator(_, value: string | undefined) {
                try {
                  parseJsonObjectArray(value ?? '', '正则脚本 (regex_scripts_json)')
                  return Promise.resolve()
                } catch (err) {
                  return Promise.reject(new Error(extractErrorMessage(err, 'regex_scripts_json 格式错误')))
                }
              },
            },
          ]}
        >
          <Input.TextArea
            rows={3}
            className="font-mono text-xs"
            placeholder='[{"name": "cleanup", "pattern": "\\s+", "replacement": " "}]'
          />
        </Form.Item>
      </Form>
    </Modal>
  )
}
