import { Alert, App, Button, Descriptions, Form, Input, Modal, Tag, Tooltip } from 'antd'
import { Copy, KeyRound, RotateCcw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { refundAdminTransaction } from '@/services/adminOpsApi'
import { extractErrorMessage } from '@/services/http'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatDateTime, formatInteger, shortUuid } from '@/utils/format'
import { createIdempotencyKey } from '@/utils/idempotency'

interface TransactionRefundFormValues {
  reason: string
}

export interface TransactionRefundModalProps {
  transaction: ApiSchema<'AdminWalletTransactionOut'> | null
  onClose: () => void
  onSuccess: (result: ApiSchema<'AdminFinanceMutationOut'>) => void
}

function currencyName(currency: 'star' | 'moon'): string {
  return currency === 'star' ? '星元' : '月华'
}

/**
 * 资金扣费流水单次防重放反向冲正弹窗。
 * 展示待冲正原单据完整上下文，自动生成单次 `Idempotency-Key` 并经二次确认调用后端防重放冲正接口。
 */
export function TransactionRefundModal({ transaction, onClose, onSuccess }: TransactionRefundModalProps) {
  const { message, modal } = App.useApp()
  const [form] = Form.useForm<TransactionRefundFormValues>()
  const [idempotencyKey, setIdempotencyKey] = useState<string>(() => createIdempotencyKey('refund'))
  const [submitting, setSubmitting] = useState(false)

  const open = transaction !== null

  useEffect(() => {
    if (transaction) {
      setIdempotencyKey(createIdempotencyKey('refund'))
    }
  }, [transaction])

  const handleCopy = async (text: string, label: string) => {
    const copied = await copyTextToClipboard(text)
    if (copied) {
      message.success(`已复制${label}`)
    } else {
      message.warning('当前环境不支持自动复制，请手动选择复制')
    }
  }

  const executeRefund = async (target: ApiSchema<'AdminWalletTransactionOut'>, reason: string) => {
    setSubmitting(true)
    try {
      const result = await refundAdminTransaction({ target_tx_id: target.id, reason }, idempotencyKey)
      const replayTag = result.idempotent_replay ? '（命中幂等重放，返回既有冲正结果）' : ''
      message.success(
        `反向冲正成功${replayTag} · 最新余额：星元 ${formatInteger(result.star_coins)} / 月华 ${formatInteger(result.moon_gems)}`,
      )
      form.resetFields()
      onSuccess(result)
      onClose()
    } catch (err) {
      message.error(extractErrorMessage(err, '反向冲正失败，请核对单据是否已被冲正'))
    } finally {
      setSubmitting(false)
    }
  }

  const handleSubmit = async () => {
    if (!transaction) return
    let values: TransactionRefundFormValues
    try {
      values = await form.validateFields()
    } catch {
      return
    }

    const cleanedReason = values.reason.trim()
    const refundAmount = Math.abs(transaction.amount)
    const userDisplay = transaction.username || transaction.user_email || shortUuid(transaction.user_id)
    const openConfirmDialog = modal.confirm

    openConfirmDialog({
      title: '确认执行单据反向冲正',
      okText: '确认冲正',
      cancelText: '取消',
      okButtonProps: { danger: true },
      content: (
        <div className="flex flex-col gap-2.5 pt-2 text-xs text-[var(--sa-text)]">
          <div className="flex items-center justify-between gap-2 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-3 py-2">
            <span className="text-[var(--sa-text-muted)]">原扣费流水 ID</span>
            <span className="break-all font-mono">{transaction.id}</span>
          </div>
          <div className="flex items-center justify-between gap-2 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-3 py-2">
            <span className="text-[var(--sa-text-muted)]">归属用户</span>
            <span className="truncate font-medium">{userDisplay}</span>
          </div>
          <div className="flex items-center justify-between gap-2 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-3 py-2">
            <span className="text-[var(--sa-text-muted)]">预计返还金额</span>
            <span className="font-mono font-semibold tabular-nums text-emerald-600 dark:text-emerald-400">
              +{formatInteger(refundAmount)} {currencyName(transaction.currency)}
            </span>
          </div>
          <div className="flex flex-col gap-1 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-3 py-2">
            <span className="text-[var(--sa-text-muted)]">冲正审批事由</span>
            <span className="break-words">{cleanedReason}</span>
          </div>
          <div className="flex flex-col gap-1 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-3 py-2">
            <span className="text-[var(--sa-text-muted)]">本次幂等键 (Idempotency-Key)</span>
            <span className="break-all font-mono text-[11px]">{idempotencyKey}</span>
          </div>
        </div>
      ),
      onOk: async () => {
        await executeRefund(transaction, cleanedReason)
      },
    })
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
          <RotateCcw className="h-4 w-4 text-rose-500" aria-hidden="true" />
          <span>资金单据反向冲正</span>
        </div>
      }
      width={600}
      confirmLoading={submitting}
      okText="提交冲正"
      cancelText="取消"
      okButtonProps={{ danger: true }}
      maskClosable={!submitting}
      closable={!submitting}
      onCancel={handleCancel}
      onOk={() => {
        void handleSubmit()
      }}
      destroyOnHidden
    >
      {transaction ? (
        <div className="flex flex-col gap-4 pt-2">
          <div className="flex items-center justify-between gap-3 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-3 py-2.5">
            <div className="flex min-w-0 flex-col gap-0.5">
              <span className="flex items-center gap-1.5 text-[11px] font-medium text-[var(--sa-text-muted)]">
                <KeyRound className="h-3.5 w-3.5 text-[var(--sa-accent)]" aria-hidden="true" />
                本次冲正幂等键（由数据库唯一索引保护，单笔流水仅允许成功冲正一次）
              </span>
              <span className="truncate font-mono text-xs text-[var(--sa-text)]" data-testid="refund-idempotency-key">
                {idempotencyKey}
              </span>
            </div>
            <Tooltip title="复制幂等键">
              <Button
                type="text"
                size="small"
                icon={<Copy className="h-3.5 w-3.5" aria-hidden="true" />}
                aria-label="复制冲正幂等键"
                onClick={() => {
                  void handleCopy(idempotencyKey, '冲正幂等键')
                }}
              />
            </Tooltip>
          </div>

          <Descriptions column={1} size="small" bordered>
            <Descriptions.Item label="原流水 ID">
              <div className="flex items-center justify-between gap-2">
                <span className="break-all font-mono text-xs">{transaction.id}</span>
                <Button
                  type="text"
                  size="small"
                  icon={<Copy className="h-3.5 w-3.5" aria-hidden="true" />}
                  aria-label="复制原流水 ID"
                  onClick={() => {
                    void handleCopy(transaction.id, '原流水 ID')
                  }}
                />
              </div>
            </Descriptions.Item>
            <Descriptions.Item label="归属用户">
              <div className="flex flex-col gap-0.5">
                <span className="text-xs font-medium text-[var(--sa-text)]">
                  {transaction.username || transaction.user_email || shortUuid(transaction.user_id)}
                </span>
                <span className="break-all font-mono text-[11px] text-[var(--sa-text-muted)]">
                  {transaction.user_email ? `${transaction.user_email} · ` : ''}
                  {transaction.user_id}
                </span>
              </div>
            </Descriptions.Item>
            <Descriptions.Item label="原扣费金额">
              <div className="flex flex-wrap items-center gap-2">
                <Tag color={transaction.currency === 'star' ? 'gold' : 'purple'}>
                  {currencyName(transaction.currency)}
                </Tag>
                <span className="font-mono font-semibold tabular-nums text-rose-600 dark:text-rose-400">
                  -{formatInteger(Math.abs(transaction.amount))}
                </span>
                <span className="text-xs text-[var(--sa-text-muted)]">
                  冲正后将返还{' '}
                  <strong className="font-mono tabular-nums text-emerald-600 dark:text-emerald-400">
                    +{formatInteger(Math.abs(transaction.amount))}
                  </strong>
                </span>
              </div>
            </Descriptions.Item>
            <Descriptions.Item label="原流水说明">{transaction.description || '—'}</Descriptions.Item>
            <Descriptions.Item label="原入账时间">
              <span className="font-mono text-xs tabular-nums">{formatDateTime(transaction.created_at)}</span>
            </Descriptions.Item>
          </Descriptions>

          <Alert
            type="info"
            showIcon
            message="反向冲正将新增一条关联原单的不可变冲正流水，不会修改或删除任何原始账本记录。"
          />

          <Form<TransactionRefundFormValues> form={form} layout="vertical" disabled={submitting}>
            <Form.Item
              label="冲正原因"
              name="reason"
              rules={[
                { required: true, message: '请填写反向冲正审批事由' },
                {
                  validator(_, value: string | undefined) {
                    const cleaned = (value ?? '').trim()
                    if (cleaned.length < 2) {
                      return Promise.reject(new Error('冲正原因至少 2 个有效字符'))
                    }
                    if (cleaned.length > 500) {
                      return Promise.reject(new Error('冲正原因不能超过 500 个字符'))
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
                placeholder="请填写异常扣费单号或退款冲正事由（必填，将记入不可篡改审计日志）"
              />
            </Form.Item>
          </Form>
        </div>
      ) : null}
    </Modal>
  )
}
