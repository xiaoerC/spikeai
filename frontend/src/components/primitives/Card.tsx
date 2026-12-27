import type { HTMLAttributes, ReactNode } from 'react'
import { cn } from '@/utils/cn'

export type BadgeTone = 'neutral' | 'amber' | 'success' | 'danger' | 'outline'

const BADGE_CLASSES: Record<BadgeTone, string> = {
  neutral: 'border-white/[0.1] bg-white/[0.06] text-[var(--naro-text-secondary)]',
  amber: 'border-amber-400/30 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
  success: 'border-emerald-400/30 bg-[var(--naro-success-soft)] text-[var(--naro-success)]',
  danger: 'border-red-400/30 bg-[var(--naro-danger-soft)] text-[var(--naro-danger)]',
  outline: 'border-white/[0.12] bg-transparent text-[var(--naro-text-muted)]',
}

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: BadgeTone
}

/** 轻量状态与标签徽标原语（克制使用，单张海报卡建议不超过 2 枚）。 */
export function Badge({ tone = 'neutral', className, children, ...rest }: BadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium leading-tight whitespace-nowrap',
        BADGE_CLASSES[tone],
        className,
      )}
      {...rest}
    >
      {children}
    </span>
  )
}

export interface SurfaceCardProps extends HTMLAttributes<HTMLDivElement> {
  padded?: boolean
}

/** 暗夜暖金浮层卡片容器原语。 */
export function SurfaceCard({ padded = true, className, children, ...rest }: SurfaceCardProps) {
  return (
    <div className={cn('naro-surface-card', padded && 'p-5', className)} {...rest}>
      {children}
    </div>
  )
}

export interface SkeletonProps extends HTMLAttributes<HTMLDivElement> {}

/** 非阻塞加载态骨架块原语。 */
export function Skeleton({ className, ...rest }: SkeletonProps) {
  return <div aria-hidden="true" className={cn('animate-pulse rounded-xl bg-white/[0.06]', className)} {...rest} />
}

export interface EmptyStateProps {
  icon?: ReactNode
  title: string
  description?: string
  action?: ReactNode
  className?: string
}

/** 统一空态占位原语，拒绝无提示空白屏。 */
export function EmptyState({ icon, title, description, action, className }: EmptyStateProps) {
  return (
    <div
      className={cn(
        'flex flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-white/[0.1] bg-white/[0.02] px-6 py-12 text-center',
        className,
      )}
    >
      {icon ? (
        <div className="flex h-11 w-11 items-center justify-center rounded-2xl border border-white/[0.08] bg-white/[0.04] text-[var(--naro-amber-bright)]">
          {icon}
        </div>
      ) : null}
      <div className="flex max-w-md flex-col gap-1">
        <h3 className="text-sm font-semibold text-[var(--naro-text)]">{title}</h3>
        {description ? (
          <p className="m-0 text-xs leading-relaxed text-[var(--naro-text-muted)]">{description}</p>
        ) : null}
      </div>
      {action ? <div className="mt-1 flex flex-wrap items-center justify-center gap-2">{action}</div> : null}
    </div>
  )
}
