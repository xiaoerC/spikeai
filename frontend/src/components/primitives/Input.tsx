import {
  forwardRef,
  type InputHTMLAttributes,
  type LabelHTMLAttributes,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from 'react'
import { cn } from '@/utils/cn'

const BASE_FIELD_CLASS =
  'w-full rounded-xl border border-white/[0.1] bg-[#121216] px-3.5 text-sm text-[var(--naro-text)] ' +
  'placeholder:text-[var(--naro-text-muted)] transition-colors duration-150 ' +
  'focus:border-amber-400/50 focus:bg-[#15151b] focus:outline-none focus:ring-2 focus:ring-amber-400/20 ' +
  'disabled:cursor-not-allowed disabled:opacity-55'

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  hasError?: boolean
}

/** 暗夜暖金单行文本输入原语。 */
export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  { hasError = false, className, ...rest },
  ref,
) {
  return (
    <input
      ref={ref}
      className={cn(
        BASE_FIELD_CLASS,
        'h-10',
        hasError && 'border-red-400/60 focus:border-red-400 focus:ring-red-400/20',
        className,
      )}
      {...rest}
    />
  )
})

export interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  hasError?: boolean
}

/** 暗夜暖金多行文本输入原语。 */
export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(function Textarea(
  { hasError = false, className, ...rest },
  ref,
) {
  return (
    <textarea
      ref={ref}
      className={cn(
        BASE_FIELD_CLASS,
        'min-h-24 py-2.5 leading-relaxed resize-y',
        hasError && 'border-red-400/60 focus:border-red-400 focus:ring-red-400/20',
        className,
      )}
      {...rest}
    />
  )
})

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  hasError?: boolean
}

/** 暗夜暖金下拉选择原语。 */
export const Select = forwardRef<HTMLSelectElement, SelectProps>(function Select(
  { hasError = false, className, children, ...rest },
  ref,
) {
  return (
    <select
      ref={ref}
      className={cn(
        BASE_FIELD_CLASS,
        'h-10 cursor-pointer',
        hasError && 'border-red-400/60 focus:border-red-400 focus:ring-red-400/20',
        className,
      )}
      {...rest}
    >
      {children}
    </select>
  )
})

export interface FieldLabelProps extends LabelHTMLAttributes<HTMLLabelElement> {
  required?: boolean
  hint?: string
}

/** 表单字段标签原语（支持必填星标与右侧补充提示）。 */
export function FieldLabel({ required = false, hint, className, children, ...rest }: FieldLabelProps) {
  return (
    <div className="flex items-baseline justify-between gap-2">
      <label className={cn('text-xs font-medium tracking-wide text-[var(--naro-text-secondary)]', className)} {...rest}>
        {children}
        {required ? <span className="ml-1 text-amber-400">*</span> : null}
      </label>
      {hint ? <span className="text-[11px] text-[var(--naro-text-muted)]">{hint}</span> : null}
    </div>
  )
}
