import * as Dialog from '@radix-ui/react-dialog'
import { X } from 'lucide-react'
import { type ReactNode, useEffect, useState } from 'react'
import { Drawer } from 'vaul'
import { Button } from '@/components/primitives/Button'
import { cn } from '@/utils/cn'

/**
 * 响应式媒体查询订阅 Hook（安全兼容无 window 测试环境并自动清理监听）。
 *
 * @example
 * const isDesktop = useMediaQuery('(min-width: 768px)')
 */
export function useMediaQuery(query: string): boolean {
  const [matches, setMatches] = useState<boolean>(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
      return false
    }
    return window.matchMedia(query).matches
  })

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
      return undefined
    }
    const mediaQuery = window.matchMedia(query)
    setMatches(mediaQuery.matches)

    const handleChange = (event: MediaQueryListEvent) => {
      setMatches(event.matches)
    }

    mediaQuery.addEventListener('change', handleChange)
    return () => {
      mediaQuery.removeEventListener('change', handleChange)
    }
  }, [query])

  return matches
}

export interface AdaptiveSheetProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description?: string
  desktopVariant?: 'drawer' | 'modal'
  className?: string
  children: ReactNode
}

/**
 * 四断点自适应浮层原语：
 * - 桌面及平板视口（`>= 768px`）渲染 Radix UI Dialog（右侧玻璃抽屉或居中弹窗）。
 * - 移动视口（`< 768px`）渲染 Vaul 手势 BottomSheet，并自动适配底部安全区。
 *
 * @example
 * <AdaptiveSheet open={open} onOpenChange={setOpen} title="上下文检视">
 *   <p>内容区</p>
 * </AdaptiveSheet>
 */
export function AdaptiveSheet({
  open,
  onOpenChange,
  title,
  description,
  desktopVariant = 'drawer',
  className,
  children,
}: AdaptiveSheetProps) {
  const isDesktop = useMediaQuery('(min-width: 768px)')

  if (isDesktop) {
    return (
      <Dialog.Root open={open} onOpenChange={onOpenChange}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/70 backdrop-blur-xs" />
          <Dialog.Content
            className={cn(
              'fixed z-50 flex flex-col border-white/[0.1] bg-[#0f0f13]/95 text-[var(--naro-text)]',
              'backdrop-blur-xl shadow-2xl outline-none overscroll-contain',
              desktopVariant === 'drawer'
                ? 'inset-y-0 right-0 w-full max-w-md border-l'
                : 'left-1/2 top-1/2 w-[calc(100%-2rem)] max-w-lg -translate-x-1/2 -translate-y-1/2 rounded-2xl border',
              className,
            )}
          >
            <div className="flex items-start justify-between gap-3 border-b border-white/[0.08] px-5 py-4">
              <div className="min-w-0 flex flex-col gap-1">
                <Dialog.Title className="text-base font-semibold tracking-tight text-[var(--naro-text)]">
                  {title}
                </Dialog.Title>
                {description ? (
                  <Dialog.Description className="text-xs text-[var(--naro-text-muted)]">
                    {description}
                  </Dialog.Description>
                ) : null}
              </div>
              <Button variant="subtle" size="icon" aria-label="关闭面板" onClick={() => onOpenChange(false)}>
                <X className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    )
  }

  return (
    <Drawer.Root open={open} onOpenChange={onOpenChange}>
      <Drawer.Portal>
        <Drawer.Overlay className="fixed inset-0 z-50 bg-black/70 backdrop-blur-xs" />
        <Drawer.Content
          className={cn(
            'fixed inset-x-0 bottom-0 z-50 flex max-h-[86dvh] flex-col rounded-t-2xl',
            'border-t border-white/[0.12] bg-[#121216] text-[var(--naro-text)]',
            'pb-[env(safe-area-inset-bottom)] shadow-2xl outline-none overscroll-contain',
            className,
          )}
        >
          <div className="mx-auto mt-3 mb-1 h-1.5 w-10 shrink-0 rounded-full bg-white/20" aria-hidden="true" />
          <div className="flex items-start justify-between gap-3 border-b border-white/[0.08] px-4 py-3">
            <div className="min-w-0 flex flex-col gap-1">
              <Drawer.Title className="text-base font-semibold text-[var(--naro-text)]">{title}</Drawer.Title>
              {description ? (
                <Drawer.Description className="text-xs text-[var(--naro-text-muted)]">{description}</Drawer.Description>
              ) : null}
            </div>
            <Button variant="subtle" size="icon" aria-label="关闭抽屉" onClick={() => onOpenChange(false)}>
              <X className="h-4 w-4" aria-hidden="true" />
            </Button>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4">{children}</div>
        </Drawer.Content>
      </Drawer.Portal>
    </Drawer.Root>
  )
}
