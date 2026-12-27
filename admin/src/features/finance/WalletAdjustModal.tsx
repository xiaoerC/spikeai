import { Alert, App, Button, Form, Input, InputNumber, Modal, Radio, Tooltip } from 'antd'
import { Copy, KeyRound, ShieldAlert } from 'lucide-react'
import { useEffect, useState } from 'react'
import { adjustAdminWallet } from '@/services/adminOpsApi'
import { extractErrorMessage } from '@/services/http'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatInteger } from '@/utils/format'
import { createIdempotencyKey } from '@/utils/idempotency'

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const MAX_SINGLE_ADJUST_AMOUNT = 10_000_000_000

interface WalletAdjustFormValues {
  user_id: string
  currency: 'star' | 'moon'
  amount: number
  reason: string
}

export interface WalletAdjustModalProps {
  open: boolean
  onClose: () => void
  onSuccess: (result: ApiSchema<'AdminFinanceMutationOut'>) => void
}

function currencyLabel(currency: 'star' | 'moon'): string {
  return currency === 'star' ? '星元 (star)' : '月华 (moon)'
}

function formatSignedAmount(amount: number): string {
  if (amount > 0) return `+${formatInteger(amount)}`
  if (amount < 0) return `-${formatInteger(Math.abs(amount))}`
  return '0'
}

/**
 * 强幂等人工资金调账弹窗。
 * 每次打开生成稳定单次 `Idempotency-Key` 防止网络重试导致重复入账或扣款，提交前经二次确认并落库审计。
 */
export function WalletAdjustModal({ open, onClose, onSuccess }: WalletAdjustModalProps) {
  const { message, modal } = App.useApp()
  const [form] = Form.useForm<WalletAdjustFormValues>()
  const [idempotencyKey, setIdempotencyKey] = useState<string>(() => createIdempotencyKey('adjust'))
  const [submitting, setSubmitting] = useState(false)

  const watchedAmount = Form.useWatch('amount', form)
  const watchedCurrency = Form.useWatch('currency', form) ?? 'star'

  useEffect(() => {
    if (open) {
      setIdempotencyKey(createIdempotencyKey('adjust'))
    }
  }, [open])

  const handleCopyKey = async () => {
    const copied = await copyTextToClipboard(idempotencyKey)
    if (copied) {
      message.success('已复制本次调账幂等键')
    } else {
      message.warning('当前环境不支持自动复制，请手动选择复制')
    }
  }

  const executeAdjust = async (payload: ApiSchema<'AdminFinanceAdjustRequest'>) => {
    setSubmitting(true)
    try {
      const result = await adjustAdminWallet(payload, idempotencyKey)
      const replayTag = result.idempotent_replay ? '（命中幂等重放，返回既有结果）' : ''
      message.success(
        `人工调账成功${replayTag} · 最新余额：星元 ${formatInteger(result.star_coins)} / 月华 ${formatInteger(result.moon_gems)}`,
      )
      form.resetFields()
      onSuccess(result)
      onClose()
    } catch (err) {
      message.error(extractErrorMessage(err, '人工资金调账失败，请核对目标用户与余额后重试'))
    } finally {
      setSubmitting(false)
    }
  }

  const handleSubmit = async () => {
    let values: WalletAdjustFormValues
    try {
      values = await form.validateFields()
    } catch {
      return
    }

    const payload: ApiSchema<'AdminFinanceAdjustRequest'> = {
      user_id: values.user_id.trim(),
      currency: values.currency,
      amount: Math.trunc(values.amount),
      reason: values.reason.trim(),
    }

    const isDebit = payload.amount < 0
    const openConfirmDialog = modal.confirm
    openConfirmDialog({
      title: '确认执行人工资金调账',
      okText: '确认调账',
      cancelText: '返回检查',
      okButtonProps: { danger: isDebit },
      content: (
        <div className="flex flex-col gap-2.5 pt-2 text-xs text-[var(--sa-text)]">
          <div className="flex items-center justify-between gap-2 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-3 py-2">
            <span className="text-[var(--sa-text-muted)]">目标用户 UUID</span>
            <span className="break-all font-mono font-medium">{payload.user_id}</span>
          </div>
          <div className="flex items-center justify-between gap-2 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-3 py-2">
            <span className="text-[var(--sa-text-muted)]">调账币种与金额</span>
            <span
              className={`font-mono font-semibold tabular-nums ${
                isDebit ? 'text-rose-600 dark:text-rose-400' : 'text-emerald-600 dark:text-emerald-400'
              }`}
            >
              {currencyLabel(payload.currency)} {formatSignedAmount(payload.amount)}
            </span>
          </div>
          <div className="flex flex-col gap-1 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-3 py-2">
            <span className="text-[var(--sa-text-muted)]">审计事由</span>
            <span className="break-words">{payload.reason}</span>
          </div>
          <div className="flex flex-col gap-1 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-3 py-2">
            <span className="text-[var(--sa-text-muted)]">单次请求幂等键 (Idempotency-Key)</span>
            <span className="break-all font-mono text-[11px]">{idempotencyKey}</span>
          </div>
        </div>
      ),
      onOk: async () => {
        await executeAdjust(payload)
      },
    })
  }

  const handleCancel = () => {
    if (submitting) return
    form.resetFields()
    onClose()
  }

  const previewAmount = typeof watchedAmount === 'number' && Number.isFinite(watchedAmount) ? watchedAmount : null

  return (
    <Modal
      open={open}
      title={
        <div className="flex items-center gap-2">
          <ShieldAlert className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
          <span>人工资金调账</span>
        </div>
      }
      width={560}
      confirmLoading={submitting}
      okText="提交调账"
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
        <div className="flex items-center justify-between gap-3 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-3 py-2.5">
          <div className="flex min-w-0 flex-col gap-0.5">
            <span className="flex items-center gap-1.5 text-[11px] font-medium text-[var(--sa-text-muted)]">
              <KeyRound className="h-3.5 w-3.5 text-[var(--sa-accent)]" aria-hidden="true" />
              本次调账幂等键（同弹窗内重试保持不变，严防重复扣款或入账）
            </span>
            <span className="truncate font-mono text-xs text-[var(--sa-text)]" data-testid="adjust-idempotency-key">
              {idempotencyKey}
            </span>
          </div>
          <Tooltip title="复制幂等键">
            <Button
              type="text"
              size="small"
              icon={<Copy className="h-3.5 w-3.5" aria-hidden="true" />}
              aria-label="复制调账幂等键"
              onClick={() => {
                void handleCopyKey()
              }}
            />
          </Tooltip>
        </div>

        <Alert
          type="warning"
          showIcon
          message="资金安全提示：调账将对目标钱包施加悲观行锁并校验变动后余额非负，操作结果永久写入不可变流水与审计日志。"
        />

        <Form<WalletAdjustFormValues>
          form={form}
          layout="vertical"
          initialValues={{ currency: 'star' }}
          disabled={submitting}
        >
          <Form.Item
            label="目标用户 UUID"
            name="user_id"
            rules={[
              { required: true, message: '请输入目标用户的 UUID' },
              {
                validator(_, value: string | undefined) {
                  if (!value || UUID_PATTERN.test(value.trim())) {
                    return Promise.resolve()
                  }
                  return Promise.reject(new Error('请输入合法的 UUID（例如 11111111-1111-4111-8111-111111111111）'))
                },
              },
            ]}
          >
            <Input className="font-mono" placeholder="请输入目标 C 端用户 UUID" allowClear />
          </Form.Item>

          <Form.Item label="调账币种" name="currency" rules={[{ required: true, message: '请选择调账币种' }]}>
            <Radio.Group optionType="button" buttonStyle="solid">
              <Radio value="star">星元 (star)</Radio>
              <Radio value="moon">月华 (moon)</Radio>
            </Radio.Group>
          </Form.Item>

          <Form.Item
            label="变动金额（非零整数：正数加款，负数扣款）"
            name="amount"
            extra={
              previewAmount !== null && previewAmount !== 0 ? (
                <span
                  className={`font-mono text-xs tabular-nums ${
                    previewAmount > 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'
                  }`}
                >
                  预计执行：{currencyLabel(watchedCurrency)} {previewAmount > 0 ? '人工加款' : '人工扣款'}{' '}
                  {formatSignedAmount(Math.trunc(previewAmount))}
                </span>
              ) : (
                <span className="text-xs text-[var(--sa-text-muted)]">正数表示入账加款，负数表示出账扣款</span>
              )
            }
            rules={[
              { required: true, message: '请输入非零整数调账金额' },
              {
                validator(_, value: number | null | undefined) {
                  if (value === null || value === undefined) {
                    return Promise.resolve()
                  }
                  if (!Number.isInteger(value) || value === 0) {
                    return Promise.reject(new Error('调账金额必须为非零整数'))
                  }
                  if (Math.abs(value) > MAX_SINGLE_ADJUST_AMOUNT) {
                    return Promise.reject(new Error('单笔调账金额超出安全上限'))
                  }
                  return Promise.resolve()
                },
              },
            ]}
          >
            <InputNumber
              className="w-full font-mono tabular-nums"
              precision={0}
              step={10}
              placeholder="例如 500 或 -100"
            />
          </Form.Item>

          <Form.Item
            label="审计事由"
            name="reason"
            rules={[
              { required: true, message: '请填写人工调账审批事由' },
              {
                validator(_, value: string | undefined) {
                  const cleaned = (value ?? '').trim()
                  if (cleaned.length < 2) {
                    return Promise.reject(new Error('审计事由至少 2 个有效字符'))
                  }
                  if (cleaned.length > 500) {
                    return Promise.reject(new Error('审计事由不能超过 500 个字符'))
                  }
                  return Promise.resolve()
                },
              },
            ]}
          >
            <Input.TextArea
              rows={3}
              maxLength={500}
              showCount
              placeholder="请填写审批单号、工单来源或人工调账原因（必填）"
            />
          </Form.Item>
        </Form>
      </div>
    </Modal>
  )
}
