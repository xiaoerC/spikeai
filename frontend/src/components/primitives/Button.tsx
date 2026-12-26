import { Loader2 } from 'lucide-react'
import { type ButtonHTMLAttributes, forwardRef } from 'react'
import { cn } from '@/utils/cn'

export type ButtonVariant = 'primary' | 'amber' | 'ghost' | 'subtle' | 'danger'
export type ButtonSize = 'sm' | 'md' | 'lg' | 'icon'

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  size?: ButtonSize
  loading?: boolean
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    'bg-[var(--naro-primary)] text-[var(--naro-primary-fg)] hover:bg-[var(--naro-primary-hover)] font-semibold shadow-sm',
  amber:
    'bg-[var(--naro-amber)] text-[#09090b] hover:bg-[var(--naro-amber-bright)] font-semibold shadow-[0_0_20px_rgba(245,158,11,0.22)]',
  ghost:
    'bg-white/[0.04] text-[var(--naro-text)] border border-white/[0.1] hover:bg-white/[0.08] hover:border-white/[0.18]',
  subtle: 'bg-transparent text-[var(--naro-text-secondary)] hover:bg-white/[0.06] hover:text-[var(--naro-text)]',
  danger: 'bg-[var(--naro-danger-soft)] text-[var(--naro-danger)] border border-red-400/25 hover:bg-red-500/20',
}

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: 'h-8 px-3 text-xs rounded-lg gap-1.5',
  md: 'h-9 px-4 text-sm rounded-xl gap-2',
  lg: 'h-11 px-5 text-sm rounded-xl gap-2',
  icon: 'h-9 w-9 rounded-xl p-0',
}

/**
 * C 端暗夜暖金唯一按钮原语。
 * 全站所有点击按钮统一复用本组件，禁止在其他业务源码中编写裸 `<button>`。
 *
 * @example
 * <Button variant="amber" onClick={handleStart}>开始叙事</Button>
 */
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = 'ghost', size = 'md', loading = false, disabled = false, type = 'button', className, children, ...rest },
  ref,
) {
  return (
    <button
      data-raw-allowed
      ref={ref}
      type={type}
      disabled={disabled || loading}
      className={cn(
        'inline-flex shrink-0 items-center justify-center whitespace-nowrap transition-colors duration-150',
        'cursor-pointer select-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400/60',
        'focus-visible:ring-offset-2 focus-visible:ring-offset-[#09090b] disabled:pointer-events-none disabled:opacity-50',
        VARIANT_CLASSES[variant],
        SIZE_CLASSES[size],
        className,
      )}
      {...rest}
    >
      {loading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
      {children}
    </button>
  )
})
