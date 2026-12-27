import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Coins, Gift, Moon, Sparkles } from 'lucide-react'
import { type FormEvent, useEffect, useState } from 'react'
import { toast } from 'sonner'
import { AdaptiveSheet } from '@/components/primitives/AdaptiveSheet'
import { Button } from '@/components/primitives/Button'
import { FieldLabel, Input, Textarea } from '@/components/primitives/Input'
import { tipCharacterCreator } from '@/services/characterApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'
import { createIdempotencyKey } from '@/utils/idempotency'

const PRESET_AMOUNTS: readonly number[] = [10, 50, 100, 500]
const MIN_TIP_AMOUNT = 10
const MAX_TIP_AMOUNT = 1_000_000

type TipCurrency = ApiSchema<'CurrencyType'>

export interface TipCreatorDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  characterId: string
  characterName: string
  creatorName: string
  onSuccess?: (result: ApiSchema<'CharacterTipData'>) => void
}

/**
 * 角色创作者打赏弹窗（桌面居中 Modal，移动端底部手势抽屉）。
 * 支持星元/月华双币种、快捷金额或自定义输入，并通过幂等键提交 90/10 分成转账。
 */
export function TipCreatorDialog({
  open,
  onOpenChange,
  characterId,
  characterName,
  creatorName,
  onSuccess,
}: TipCreatorDialogProps) {
  const queryClient = useQueryClient()
  const [currency, setCurrency] = useState<TipCurrency>('star')
  const [amountInput, setAmountInput] = useState('50')
  const [note, setNote] = useState('')
  const [errorMsg, setErrorMsg] = useState('')

  useEffect(() => {
    if (!open) {
      setCurrency('star')
      setAmountInput('50')
      setNote('')
      setErrorMsg('')
    }
  }, [open])

  const parsedAmount = Number(amountInput)
  const isValidAmount =
    Number.isInteger(parsedAmount) && parsedAmount >= MIN_TIP_AMOUNT && parsedAmount <= MAX_TIP_AMOUNT
  const currencyLabel = currency === 'moon' ? '月华' : '星元'
  const estimatedCreatorNet = isValidAmount ? Math.floor(parsedAmount * 0.9) : 0

  const tipMutation = useMutation({
    mutationFn: (payload: ApiSchema<'CharacterTipRequest'>) =>
      tipCharacterCreator(characterId, payload, createIdempotencyKey('tip')),
    onSuccess: async (result) => {
      const unit = result.tip.currency === 'moon' ? '月华' : '星元'
      queryClient.setQueryData<ApiSchema<'CharacterDetailData'>>(queryKeys.character(characterId), (prev) => {
        if (!prev) return prev
        return {
          ...prev,
          metrics: {
            ...prev.metrics,
            tip_total_coins: result.tip_total_coins,
          },
        }
      })
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.character(characterId) }),
        queryClient.invalidateQueries({ queryKey: queryKeys.wallet() }),
      ])
      toast.success(
        `打赏成功，创作者实得 ${result.tip.creator_net_amount} ${unit}，当前剩余 ${result.tip.sender_balance_after} ${unit}`,
      )
      onSuccess?.(result)
      onOpenChange(false)
    },
    onError: (err) => {
      const msg = extractErrorMessage(err, '打赏失败，请确认余额充足后重试')
      setErrorMsg(msg)
      toast.error(msg)
    },
  })

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setErrorMsg('')

    if (!Number.isInteger(parsedAmount) || parsedAmount < MIN_TIP_AMOUNT) {
      setErrorMsg(`打赏金额需为不低于 ${MIN_TIP_AMOUNT} 的整数`)
      return
    }
    if (parsedAmount > MAX_TIP_AMOUNT) {
      setErrorMsg(`单次打赏金额不能超过 ${MAX_TIP_AMOUNT.toLocaleString()}`)
      return
    }

    tipMutation.mutate({
      amount: parsedAmount,
      currency,
      note: note.trim(),
    })
  }

  return (
    <AdaptiveSheet
      open={open}
      onOpenChange={onOpenChange}
      title="打赏支持创作者"
      description={`向《${characterName}》的创作者 ${creatorName} 表达认可与支持。`}
      desktopVariant="modal"
      className="max-w-md"
    >
      <form onSubmit={handleSubmit} className="flex flex-col gap-4" noValidate>
        <div className="flex flex-col gap-1.5">
          <FieldLabel>选择打赏币种</FieldLabel>
          <div className="grid grid-cols-2 gap-2 rounded-xl border border-white/[0.08] bg-white/[0.03] p-1">
            <Button
              variant="subtle"
              size="sm"
              aria-pressed={currency === 'star'}
              disabled={tipMutation.isPending}
              onClick={() => setCurrency('star')}
              className={cn(
                'h-9 text-xs font-medium',
                currency === 'star' && 'bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
              )}
            >
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              星元
            </Button>
            <Button
              variant="subtle"
              size="sm"
              aria-pressed={currency === 'moon'}
              disabled={tipMutation.isPending}
              onClick={() => setCurrency('moon')}
              className={cn(
                'h-9 text-xs font-medium',
                currency === 'moon' && 'bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
              )}
            >
              <Moon className="h-3.5 w-3.5" aria-hidden="true" />
              月华
            </Button>
          </div>
        </div>

        <div className="flex flex-col gap-2">
          <FieldLabel htmlFor="tip-custom-amount" required hint={`最低 ${MIN_TIP_AMOUNT} ${currencyLabel}`}>
            打赏数额
          </FieldLabel>
          <div className="grid grid-cols-4 gap-2">
            {PRESET_AMOUNTS.map((preset) => {
              const active = amountInput.trim() === String(preset)
              return (
                <Button
                  key={preset}
                  variant="ghost"
                  size="sm"
                  aria-pressed={active}
                  disabled={tipMutation.isPending}
                  onClick={() => {
                    setAmountInput(String(preset))
                    setErrorMsg('')
                  }}
                  className={cn(
                    'h-9 tabular-nums',
                    active && 'border-amber-400/50 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
                  )}
                >
                  {preset}
                </Button>
              )
            })}
          </div>
          <Input
            id="tip-custom-amount"
            type="number"
            inputMode="numeric"
            min={MIN_TIP_AMOUNT}
            max={MAX_TIP_AMOUNT}
            step={1}
            placeholder={`请输入整数金额（至少 ${MIN_TIP_AMOUNT}）`}
            value={amountInput}
            hasError={Boolean(errorMsg)}
            disabled={tipMutation.isPending}
            onChange={(e) => {
              setAmountInput(e.target.value)
              if (errorMsg) setErrorMsg('')
            }}
            className="tabular-nums"
          />
        </div>

        <div className="flex items-start gap-2.5 rounded-xl border border-amber-400/20 bg-[var(--naro-amber-soft)] px-3.5 py-2.5">
          <Coins className="mt-0.5 h-4 w-4 shrink-0 text-[var(--naro-amber-bright)]" aria-hidden="true" />
          <div className="flex flex-col gap-0.5 text-xs leading-relaxed text-[var(--naro-text-secondary)]">
            <span className="font-medium text-[var(--naro-amber-bright)]">创作者实得 90% 分成</span>
            <span className="tabular-nums">
              {isValidAmount
                ? `本次打赏 ${parsedAmount} ${currencyLabel}，创作者预计到账 ${estimatedCreatorNet} ${currencyLabel}，平台服务费 10%。`
                : '创作者获得打赏总额的 90% 收益，平台收取 10% 服务费。'}
            </span>
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <FieldLabel htmlFor="tip-note" hint="可选，最多 200 字">
            附言鼓励
          </FieldLabel>
          <Textarea
            id="tip-note"
            maxLength={200}
            rows={3}
            placeholder="写一句想对创作者说的话..."
            value={note}
            disabled={tipMutation.isPending}
            onChange={(e) => setNote(e.target.value)}
            className="min-h-20"
          />
        </div>

        {errorMsg ? (
          <p
            role="alert"
            className="m-0 rounded-xl border border-red-400/25 bg-[var(--naro-danger-soft)] px-3.5 py-2.5 text-xs text-red-200"
          >
            {errorMsg}
          </p>
        ) : null}

        <div className="flex items-center justify-end gap-2.5 pt-1">
          <Button variant="ghost" size="md" disabled={tipMutation.isPending} onClick={() => onOpenChange(false)}>
            取消
          </Button>
          <Button type="submit" variant="amber" size="md" loading={tipMutation.isPending}>
            <Gift className="h-4 w-4" aria-hidden="true" />
            确认打赏{isValidAmount ? ` ${parsedAmount} ${currencyLabel}` : ''}
          </Button>
        </div>
      </form>
    </AdaptiveSheet>
  )
}
