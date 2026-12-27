import { AlertTriangle } from 'lucide-react'
import { AdaptiveSheet } from '@/components/primitives/AdaptiveSheet'
import { Button } from '@/components/primitives/Button'

export interface ConfirmDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description: string
  confirmLabel?: string
  cancelLabel?: string
  destructive?: boolean
  loading?: boolean
  onConfirm: () => void | Promise<void>
}

/**
 * 统一破坏性/重要操作二次确认弹窗（桌面居中 Modal，移动端底部 Vaul Sheet）。
 * 全站严禁调用 `window.confirm`，统一复用本原语。
 */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel = '确认执行',
  cancelLabel = '取消',
  destructive = false,
  loading = false,
  onConfirm,
}: ConfirmDialogProps) {
  return (
    <AdaptiveSheet open={open} onOpenChange={onOpenChange} title={title} desktopVariant="modal" className="max-w-md">
      <div className="flex flex-col gap-5">
        <div className="flex items-start gap-3 rounded-xl border border-white/[0.08] bg-white/[0.03] p-3.5">
          {destructive ? (
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-[var(--naro-danger)]" aria-hidden="true" />
          ) : null}
          <p className="m-0 text-sm leading-relaxed text-[var(--naro-text-secondary)]">{description}</p>
        </div>

        <div className="flex items-center justify-end gap-2.5">
          <Button variant="ghost" size="md" disabled={loading} onClick={() => onOpenChange(false)}>
            {cancelLabel}
          </Button>
          <Button
            variant={destructive ? 'danger' : 'primary'}
            size="md"
            loading={loading}
            onClick={() => {
              void onConfirm()
            }}
          >
            {confirmLabel}
          </Button>
        </div>
      </div>
    </AdaptiveSheet>
  )
}
