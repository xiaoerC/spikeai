import { Alert, App, Button, Checkbox, Empty, Form, Input, Tag } from 'antd'
import { Copy, Play, ShieldAlert, Terminal } from 'lucide-react'
import { useState } from 'react'
import { PermissionGuard } from '@/components/auth/PermissionGuard'
import { runAdminRegexSandbox } from '@/services/adminAiApi'
import { extractErrorMessage } from '@/services/http'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatInteger } from '@/utils/format'

type RegexFlag = 'i' | 'm' | 's'

interface RegexSandboxFormValues {
  pattern: string
  replacement?: string
  flags?: RegexFlag[]
  sample_text?: string
}

const FLAG_OPTIONS: Array<{ value: RegexFlag; label: string }> = [
  { value: 'i', label: 'i · 忽略大小写' },
  { value: 'm', label: 'm · 多行锚点 (^/$)' },
  { value: 's', label: 's · 点号匹配换行' },
]

/**
 * 0.2s 防 ReDoS 正则安全测试沙箱标签页。
 * 强制经由后端 0.2s 超时熔断引擎执行替换测试，当检测到灾难性回溯触发超时时以红色告警明确提示。
 */
export function RegexSandboxTab() {
  const { message } = App.useApp()
  const [form] = Form.useForm<RegexSandboxFormValues>()
  const [running, setRunning] = useState(false)
  const [result, setResult] = useState<ApiSchema<'AdminRegexSandboxOut'> | null>(null)
  const [runError, setRunError] = useState<string | null>(null)

  const handleRunRegex = async (values: RegexSandboxFormValues) => {
    setRunning(true)
    setRunError(null)
    try {
      const payload: ApiSchema<'AdminRegexSandboxRequest'> = {
        pattern: values.pattern,
        replacement: values.replacement ?? '',
        flags: values.flags ?? [],
        sample_text: values.sample_text ?? '',
      }
      const response = await runAdminRegexSandbox(payload)
      setResult(response)
      if (response.timed_out) {
        message.error(`已触发 0.2s 防 ReDoS 超时熔断（耗时 ${formatInteger(response.elapsed_ms)} ms）`)
      } else {
        message.success(
          `沙箱验证完成：命中 ${formatInteger(response.matched_count)} 处，耗时 ${formatInteger(response.elapsed_ms)} ms`,
        )
      }
    } catch (err) {
      const msg = extractErrorMessage(err, '正则沙箱测试失败，请检查表达式语法')
      setRunError(msg)
      message.error(msg)
    } finally {
      setRunning(false)
    }
  }

  const handleCopyOutput = async () => {
    if (!result) return
    const copied = await copyTextToClipboard(result.output_text)
    if (copied) {
      message.success('已复制沙箱输出文本')
    } else {
      message.warning('当前环境不支持自动复制，请手动选择复制')
    }
  }

  return (
    <div className="grid min-w-0 grid-cols-1 gap-4 xl:grid-cols-12">
      <div className="sa-card flex min-w-0 flex-col gap-4 p-5 xl:col-span-5">
        <div className="flex items-center gap-2">
          <Terminal className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
          <h3 className="m-0 text-sm font-semibold text-[var(--sa-text)]">0.2s 正则规则验证输入</h3>
        </div>

        <Alert
          type="info"
          showIcon
          message="后端强制启用 0.2s 防 ReDoS 超时熔断保护，避免恶意回溯正则拖垮对话后处理流水线。"
        />

        <Form<RegexSandboxFormValues>
          form={form}
          layout="vertical"
          initialValues={{ replacement: '', flags: [], sample_text: '' }}
          disabled={running}
          onFinish={(values) => {
            void handleRunRegex(values)
          }}
        >
          <Form.Item
            label="正则表达式 (pattern)"
            name="pattern"
            rules={[
              { required: true, message: '请输入待测试的正则表达式' },
              { max: 2000, message: '正则表达式不能超过 2000 个字符' },
            ]}
          >
            <Input className="font-mono" placeholder="例如 <thinking>[\s\S]*?</thinking>" allowClear />
          </Form.Item>

          <Form.Item
            label="替换模板 (replacement)"
            name="replacement"
            rules={[{ max: 4000, message: '替换模板不能超过 4000 个字符' }]}
          >
            <Input className="font-mono" placeholder="留空表示移除匹配片段" allowClear />
          </Form.Item>

          <Form.Item label="正则标志位 (flags)" name="flags">
            <Checkbox.Group options={FLAG_OPTIONS} className="flex flex-wrap gap-3" />
          </Form.Item>

          <Form.Item
            label="样本文本 (sample_text)"
            name="sample_text"
            rules={[{ max: 50000, message: '样本文本不能超过 50000 个字符' }]}
          >
            <Input.TextArea
              rows={6}
              className="font-mono text-xs"
              placeholder="输入待验证的对话原文或可能触发回溯的压力测试样本"
            />
          </Form.Item>

          <PermissionGuard
            code="admin:tavern:write"
            fallback={
              <Alert type="info" showIcon message="当前账号缺少 admin:tavern:write 权限，无法提交后端正则沙箱计算" />
            }
          >
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <Button
                type="primary"
                htmlType="submit"
                loading={running}
                icon={<Play className="h-3.5 w-3.5" aria-hidden="true" />}
              >
                执行 0.2s 安全沙箱测试
              </Button>
              <Button
                disabled={running}
                onClick={() => {
                  form.resetFields()
                  setResult(null)
                  setRunError(null)
                }}
              >
                清空重填
              </Button>
            </div>
          </PermissionGuard>
        </Form>
      </div>

      <div className="sa-card flex min-w-0 flex-col gap-4 p-5 xl:col-span-7">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
            <h3 className="m-0 text-sm font-semibold text-[var(--sa-text)]">沙箱执行报告与替换结果</h3>
          </div>
          {result ? (
            <Button
              size="small"
              icon={<Copy className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => {
                void handleCopyOutput()
              }}
            >
              复制输出文本
            </Button>
          ) : null}
        </div>

        {runError ? <Alert type="error" showIcon message="正则沙箱请求异常" description={runError} /> : null}

        {result ? (
          <div className="flex flex-col gap-4">
            {result.timed_out ? (
              <Alert
                type="error"
                showIcon
                message="已触发 0.2s 防 ReDoS 超时熔断保护"
                description={`该正则表达式存在高危回溯风险，执行耗时达到 ${formatInteger(result.elapsed_ms)} ms 并已被安全引擎强行熔断；输出文本已原样回退保留。详情：${result.detail}`}
              />
            ) : (
              <Alert
                type="success"
                showIcon
                message="正则安全沙箱校验通过"
                description={result.detail || '规则在安全耗时阈值内完成匹配与替换。'}
              />
            )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] p-3">
                <div className="text-[11px] text-[var(--sa-text-muted)]">替换命中次数 (matched_count)</div>
                <div className="mt-1 font-mono text-base font-semibold tabular-nums text-[var(--sa-text)]">
                  {formatInteger(result.matched_count)}
                </div>
              </div>
              <div className="rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] p-3">
                <div className="text-[11px] text-[var(--sa-text-muted)]">实际执行耗时 (elapsed_ms)</div>
                <div className="mt-1 font-mono text-base font-semibold tabular-nums text-[var(--sa-text)]">
                  {formatInteger(result.elapsed_ms)} ms
                </div>
              </div>
              <div className="rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] p-3">
                <div className="text-[11px] text-[var(--sa-text-muted)]">防 ReDoS 熔断状态</div>
                <div className="mt-1">
                  <Tag color={result.timed_out ? 'red' : 'green'}>
                    {result.timed_out ? '0.2s 超时已熔断' : '安全通过'}
                  </Tag>
                </div>
              </div>
            </div>

            <div className="flex flex-col gap-1.5">
              <span className="text-xs font-medium text-[var(--sa-text-muted)]">输出文本 (output_text)</span>
              <pre className="m-0 min-h-40 max-h-96 overflow-auto rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] p-4 font-mono text-xs leading-relaxed whitespace-pre-wrap break-words text-[var(--sa-text)]">
                {result.output_text || '（空输出）'}
              </pre>
            </div>
          </div>
        ) : (
          <div className="flex flex-1 items-center justify-center py-12">
            <Empty description="填写正则表达式与样本文本，验证替换效果及 0.2s 防 ReDoS 安全保护" />
          </div>
        )}
      </div>
    </div>
  )
}
