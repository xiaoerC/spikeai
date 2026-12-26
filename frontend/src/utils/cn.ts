import { type ClassValue, clsx } from 'clsx'
import { twMerge } from 'tailwind-merge'

/**
 * 合并条件类名并解析 Tailwind CSS v4 冲突原子类。
 *
 * @example
 * cn('px-3 py-2', isActive && 'bg-amber-500/15 text-amber-300')
 */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs))
}
