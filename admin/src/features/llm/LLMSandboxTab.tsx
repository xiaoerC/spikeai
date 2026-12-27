import { useQuery } from '@tanstack/react-query'
import { Alert, App, Button, Collapse, Empty, Form, Input, InputNumber, Select, Tag } from 'antd'
import { Brain, Copy, Play, RefreshCw, Sparkles } from 'lucide-react'
import { useMemo, useState } from 'react'
import { PermissionGuard } from '@/components/auth/PermissionGuard'
import { fetchAdminLLMModels, runAdminLLMSandboxChat } from '@/services/adminAiApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatInteger } from '@/utils/format'

interface SandboxFormValues {
  model_id: string
  system_prompt?: string
  prompt: string
  temperature: number
  max_tokens: number
}

const PROVIDER_TYPE_COLOR: Record<ApiSchema<'ProviderType'>, string> = {
  openai: 'blue',
  anthropic: 'purple',
  gemini: 'cyan',
  ollama: 'geekblue',
}

/**
 * 后台真实模型单轮对话测试沙箱标签页。
 * 选择已启用规范化模型，发起真实上游单轮推理请求并展示正文响应、可折叠思考链、Token 消耗与耗时。
 */
export function LLMSandboxTab() {
  const { message } = App.useApp()
  const [form] = Form.useForm<SandboxFormValues>()
  const [running, setRunning] = useState(false)
  const [result, setResult] = useState<ApiSchema<'AdminLLMSandboxChatOut'> | null>(null)
  const [runError, setRunError] = useState<string | null>(null)

  const enabledModelsQuery = useQuery({
    queryKey: queryKeys.llmModels({ is_enabled: true }),
    queryFn: ({ signal }) => fetchAdminLLMModels({ is_enabled: true }, signal),
  })

  const modelOptions = useMemo(
    () =>
      (enabledModelsQuery.data ?? []).map((item) => ({
        value: item.id,
        label: `${item.display_name} (${item.model_key})${item.provider_name ? ` · ${item.provider_name}` : ''}`,
      })),
    [enabledModelsQuery.data],
  )

  const handleRunSandbox = async (values: SandboxFormValues) => {
    setRunning(true)
    setRunError(null)
    try {
      const payload: ApiSchema<'AdminLLMSandboxChatRequest'> = {
        model_id: values.model_id,
        system_prompt: values.system_prompt ?? '',
        prompt: values.prompt.trim(),
        temperature: values.temperature,
        max_tokens: Math.trunc(values.max_tokens),
      }
      const response = await runAdminLLMSandboxChat(payload)
      setResult(response)
      message.success(`沙箱推理完成 · 耗时 ${formatInteger(response.latency_ms)} ms`)
    } catch (err) {
      const msg = extractErrorMessage(err, '上游模型沙箱请求失败，请检查渠道连通性与密钥配置')
      setRunError(msg)
      message.error(msg)
    } finally {
      setRunning(false)
    }
  }

  const handleCopyReply = async () => {
    if (!result?.reply) return
    const copied = await copyTextToClipboard(result.reply)
    if (copied) {
      message.success('已复制模型响应正文')
    } else {
      message.warning('当前环境不支持自动复制，请手动选择复制')
    }
  }

  return (
    <div className="grid min-w-0 grid-cols-1 gap-4 xl:grid-cols-12">
      <div className="sa-card flex min-w-0 flex-col gap-4 p-5 xl:col-span-5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
            <h3 className="m-0 text-sm font-semibold text-[var(--sa-text)]">真实上游单轮对话参数</h3>
          </div>
          <Button
            size="small"
            loading={enabledModelsQuery.isFetching}
            icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => {
              void enabledModelsQuery.refetch()
            }}
          >
            刷新模型
          </Button>
        </div>

        {enabledModelsQuery.isError ? (
          <Alert
            type="error"
            showIcon
            message="加载可用模型列表失败"
            description={extractErrorMessage(enabledModelsQuery.error, '请检查后端服务状态')}
          />
        ) : null}

        <Form<SandboxFormValues>
          form={form}
          layout="vertical"
          initialValues={{ temperature: 0.7, max_tokens: 512, system_prompt: '' }}
          disabled={running}
          onFinish={(values) => {
            void handleRunSandbox(values)
          }}
        >
          <Form.Item
            label="选择已启用模型"
            name="model_id"
            rules={[{ required: true, message: '请选择用于测试的启用模型' }]}
          >
            <Select
              showSearch
              optionFilterProp="label"
              loading={enabledModelsQuery.isPending}
              placeholder="请选择已启用模型"
              options={modelOptions}
            />
          </Form.Item>

          <Form.Item
            label="系统提示词 (System Prompt)"
            name="system_prompt"
            rules={[{ max: 4000, message: '系统提示词不能超过 4000 个字符' }]}
          >
            <Input.TextArea rows={3} maxLength={4000} showCount placeholder="可选，定义角色设定或输出约束" />
          </Form.Item>

          <Form.Item
            label="测试提示词 (User Prompt)"
            name="prompt"
            rules={[
              { required: true, message: '请输入测试提示词' },
              {
                validator(_, value: string | undefined) {
                  if ((value ?? '').trim().length > 0) return Promise.resolve()
                  return Promise.reject(new Error('测试提示词不能为空白字符'))
                },
              },
              { max: 8000, message: '测试提示词不能超过 8000 个字符' },
            ]}
          >
            <Input.TextArea rows={5} maxLength={8000} showCount placeholder="输入待验证的单轮测试提示词" />
          </Form.Item>

          <div className="grid grid-cols-1 gap-x-4 sm:grid-cols-2">
            <Form.Item
              label="采样温度 (Temperature)"
              name="temperature"
              rules={[{ required: true, message: '请输入采样温度' }]}
            >
              <InputNumber className="w-full font-mono tabular-nums" min={0} max={2} step={0.1} precision={2} />
            </Form.Item>
            <Form.Item
              label="最大输出 Token (max_tokens)"
              name="max_tokens"
              rules={[{ required: true, message: '请输入最大输出 Token 上限' }]}
            >
              <InputNumber className="w-full font-mono tabular-nums" min={16} max={8192} step={64} precision={0} />
            </Form.Item>
          </div>

          <PermissionGuard
            code="admin:llm:write"
            fallback={
              <Alert type="info" showIcon message="当前账号缺少 admin:llm:write 写权限，无法发起真实上游沙箱对话测试" />
            }
          >
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <Button
                type="primary"
                htmlType="submit"
                loading={running}
                icon={<Play className="h-3.5 w-3.5" aria-hidden="true" />}
              >
                发送沙箱测试
              </Button>
              <Button
                disabled={running}
                onClick={() => {
                  form.resetFields()
                  setResult(null)
                  setRunError(null)
                }}
              >
                重置输入
              </Button>
            </div>
          </PermissionGuard>
        </Form>
      </div>

      <div className="sa-card flex min-w-0 flex-col gap-4 p-5 xl:col-span-7">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Brain className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
            <h3 className="m-0 text-sm font-semibold text-[var(--sa-text)]">真实上游响应观测</h3>
          </div>
          {result ? (
            <Button
              size="small"
              icon={<Copy className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => {
                void handleCopyReply()
              }}
            >
              复制正文
            </Button>
          ) : null}
        </div>

        {runError ? <Alert type="error" showIcon message="上游沙箱调用异常" description={runError} /> : null}

        {result ? (
          <div className="flex flex-col gap-4">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] p-3">
                <div className="text-[11px] text-[var(--sa-text-muted)]">真实延迟</div>
                <div className="mt-1 font-mono text-base font-semibold tabular-nums text-[var(--sa-text)]">
                  {formatInteger(result.latency_ms)} ms
                </div>
              </div>
              <div className="rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] p-3">
                <div className="text-[11px] text-[var(--sa-text-muted)]">输入 Token</div>
                <div className="mt-1 font-mono text-base font-semibold tabular-nums text-[var(--sa-text)]">
                  {formatInteger(result.input_tokens)}
                </div>
              </div>
              <div className="rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] p-3">
                <div className="text-[11px] text-[var(--sa-text-muted)]">输出 Token</div>
                <div className="mt-1 font-mono text-base font-semibold tabular-nums text-[var(--sa-text)]">
                  {formatInteger(result.output_tokens)}
                </div>
              </div>
              <div className="rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] p-3">
                <div className="text-[11px] text-[var(--sa-text-muted)]">总计 Token</div>
                <div className="mt-1 font-mono text-base font-semibold tabular-nums text-[var(--sa-accent)]">
                  {formatInteger(result.total_tokens)}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 text-xs">
              <Tag color={PROVIDER_TYPE_COLOR[result.provider_type]}>{result.provider_type}</Tag>
              <Tag className="font-mono">{result.model_key}</Tag>
              {result.finish_reason ? <Tag color="default">finish: {result.finish_reason}</Tag> : null}
            </div>

            {result.reasoning?.trim() ? (
              <Collapse
                size="small"
                items={[
                  {
                    key: 'reasoning',
                    label: '模型思考链 (Reasoning)',
                    children: (
                      <pre className="m-0 max-h-60 overflow-auto whitespace-pre-wrap break-words font-mono text-xs text-[var(--sa-text-secondary)]">
                        {result.reasoning}
                      </pre>
                    ),
                  },
                ]}
              />
            ) : null}

            <div className="flex flex-col gap-1.5">
              <span className="text-xs font-medium text-[var(--sa-text-muted)]">模型返回正文</span>
              <div className="min-h-40 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] p-4 text-xs leading-relaxed whitespace-pre-wrap break-words text-[var(--sa-text)]">
                {result.reply}
              </div>
            </div>
          </div>
        ) : (
          <div className="flex flex-1 items-center justify-center py-12">
            <Empty description="选择启用模型并发送测试提示词，验证真实解密与上游推理链路" />
          </div>
        )}
      </div>
    </div>
  )
}
