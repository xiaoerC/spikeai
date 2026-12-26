import {
  Compass,
  Flame,
  Maximize2,
  MessageSquare,
  Minimize2,
  PanelLeftClose,
  PanelLeftOpen,
  PanelRightOpen,
  Sparkles,
  User,
} from 'lucide-react'
import type { ReactNode } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router'
import { Button } from '@/components/primitives/Button'
import { useUiStore } from '@/stores/uiStore'
import { cn } from '@/utils/cn'

interface NavItem {
  id: string
  label: string
  path: string
  icon: ReactNode
}

const NAV_ITEMS: ReadonlyArray<NavItem> = [
  { id: 'discover', label: '发现', path: '/', icon: <Compass className="h-4 w-4" aria-hidden="true" /> },
  { id: 'chat', label: '对话', path: '/chat', icon: <MessageSquare className="h-4 w-4" aria-hidden="true" /> },
  { id: 'studio', label: '工坊', path: '/studio', icon: <Sparkles className="h-4 w-4" aria-hidden="true" /> },
  { id: 'feed', label: '动态', path: '/feed', icon: <Flame className="h-4 w-4" aria-hidden="true" /> },
  { id: 'profile', label: '我的', path: '/profile', icon: <User className="h-4 w-4" aria-hidden="true" /> },
]

function isNavItemActive(pathname: string, itemPath: string): boolean {
  if (itemPath === '/') {
    return pathname === '/'
  }
  return pathname === itemPath || pathname.startsWith(`${itemPath}/`)
}

/**
 * 叙梦 Naro 四断点自适应暗夜暖金主壳层：
 * - `< 768px`：顶部极简品牌栏 + 底部固定 5-Tab 玻璃导航栏
 * - `768px–1279px`：左侧自动收敛为 `64px` 极简图标轨
 * - `>= 1280px`：左侧 `224px` 可折叠导航栏（折叠后 `64px`）
 * - 支持 `immersiveFocus` 沉浸阅读/叙事专注态全画幅展开
 */
export function AppShell() {
  const location = useLocation()
  const navigate = useNavigate()
  const sidebarCollapsed = useUiStore((state) => state.sidebarCollapsed)
  const toggleSidebarCollapsed = useUiStore((state) => state.toggleSidebarCollapsed)
  const immersiveFocus = useUiStore((state) => state.immersiveFocus)
  const toggleImmersiveFocus = useUiStore((state) => state.toggleImmersiveFocus)
  const toggleInspectorOpen = useUiStore((state) => state.toggleInspectorOpen)

  return (
    <div className="naro-ambient-aura flex min-h-dvh w-full bg-[var(--naro-bg)] text-[var(--naro-text)]">
      {!immersiveFocus ? (
        <aside
          aria-label="主导航侧边栏"
          className={cn(
            'hidden md:sticky md:top-0 md:flex md:h-dvh md:shrink-0 md:flex-col',
            'border-r border-white/[0.08] bg-[var(--naro-sidebar)] transition-[width] duration-200 overscroll-contain',
            sidebarCollapsed ? 'md:w-16 xl:w-16' : 'md:w-16 xl:w-56',
          )}
        >
          <div className="flex h-14 items-center justify-between gap-2 border-b border-white/[0.06] px-3">
            <div className="flex min-w-0 items-center gap-2.5">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-amber-400/30 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]">
                <Sparkles className="h-4 w-4" aria-hidden="true" />
              </div>
              <div className={cn('hidden min-w-0 flex-col', sidebarCollapsed ? 'xl:hidden' : 'xl:flex')}>
                <span className="truncate text-sm font-semibold tracking-tight text-[var(--naro-text)]">叙梦 Naro</span>
                <span className="truncate text-[11px] text-[var(--naro-text-muted)]">Obsidian Narrative</span>
              </div>
            </div>
            <Button
              variant="subtle"
              size="icon"
              aria-label={sidebarCollapsed ? '展开侧边栏' : '折叠侧边栏'}
              className="hidden h-8 w-8 xl:inline-flex"
              onClick={toggleSidebarCollapsed}
            >
              {sidebarCollapsed ? (
                <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
              ) : (
                <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
              )}
            </Button>
          </div>

          <nav aria-label="主频道导航" className="flex flex-1 flex-col gap-1.5 overflow-y-auto p-2.5">
            {NAV_ITEMS.map((item) => {
              const active = isNavItemActive(location.pathname, item.path)
              return (
                <Button
                  key={item.id}
                  variant="subtle"
                  size="md"
                  aria-label={item.label}
                  aria-current={active ? 'page' : undefined}
                  onClick={() => navigate(item.path)}
                  className={cn(
                    'h-10 w-full justify-center px-2.5',
                    !sidebarCollapsed && 'xl:justify-start xl:px-3',
                    active &&
                      'border border-amber-400/25 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)] hover:bg-amber-500/20',
                  )}
                >
                  {item.icon}
                  <span className={cn('hidden truncate text-sm', !sidebarCollapsed && 'xl:inline')}>{item.label}</span>
                </Button>
              )
            })}
          </nav>

          <div className="flex flex-col gap-1.5 border-t border-white/[0.06] p-2.5">
            <Button
              variant="subtle"
              size="md"
              aria-label="打开检视面板"
              onClick={toggleInspectorOpen}
              className={cn('h-9 w-full justify-center px-2.5', !sidebarCollapsed && 'xl:justify-start xl:px-3')}
            >
              <PanelRightOpen className="h-4 w-4" aria-hidden="true" />
              <span className={cn('hidden truncate text-xs', !sidebarCollapsed && 'xl:inline')}>上下文检视</span>
            </Button>
            <Button
              variant="subtle"
              size="md"
              aria-label="进入沉浸专注模式"
              onClick={toggleImmersiveFocus}
              className={cn('h-9 w-full justify-center px-2.5', !sidebarCollapsed && 'xl:justify-start xl:px-3')}
            >
              <Maximize2 className="h-4 w-4" aria-hidden="true" />
              <span className={cn('hidden truncate text-xs', !sidebarCollapsed && 'xl:inline')}>沉浸专注</span>
            </Button>
          </div>
        </aside>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        {!immersiveFocus ? (
          <header className="sticky top-0 z-30 flex h-13 items-center justify-between gap-3 border-b border-white/[0.08] bg-[#09090b]/90 px-4 backdrop-blur-xl md:hidden">
            <div className="flex min-w-0 items-center gap-2">
              <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-amber-400/30 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]">
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              </div>
              <span className="truncate text-sm font-semibold tracking-tight text-[var(--naro-text)]">叙梦 Naro</span>
            </div>
            <div className="flex items-center gap-1.5">
              <Button variant="ghost" size="sm" onClick={toggleInspectorOpen}>
                <PanelRightOpen className="h-3.5 w-3.5" aria-hidden="true" />
                检视
              </Button>
              <Button variant="subtle" size="icon" aria-label="切换沉浸专注" onClick={toggleImmersiveFocus}>
                <Maximize2 className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>
          </header>
        ) : (
          <div className="sticky top-0 z-30 flex items-center justify-end gap-2 px-4 pt-3 md:px-6">
            <Button variant="ghost" size="sm" onClick={toggleImmersiveFocus}>
              <Minimize2 className="h-3.5 w-3.5" aria-hidden="true" />
              退出沉浸专注
            </Button>
          </div>
        )}

        <main
          className={cn(
            'min-w-0 flex-1 overflow-x-clip px-4 py-5 md:px-6 md:py-6 xl:px-8',
            !immersiveFocus && 'pb-24 md:pb-8',
          )}
        >
          <Outlet />
        </main>
      </div>

      {!immersiveFocus ? (
        <nav
          aria-label="移动端底部导航"
          className="fixed inset-x-0 bottom-0 z-40 border-t border-white/[0.08] bg-[#0c0c10]/92 backdrop-blur-xl pb-[env(safe-area-inset-bottom)] md:hidden"
        >
          <div className="grid grid-cols-5 gap-1 px-2 py-1.5">
            {NAV_ITEMS.map((item) => {
              const active = isNavItemActive(location.pathname, item.path)
              return (
                <Button
                  key={item.id}
                  variant="subtle"
                  size="sm"
                  aria-current={active ? 'page' : undefined}
                  onClick={() => navigate(item.path)}
                  className={cn(
                    'h-12 flex-col gap-1 rounded-xl px-1 text-[11px] font-medium',
                    active && 'bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
                  )}
                >
                  {item.icon}
                  <span>{item.label}</span>
                </Button>
              )
            })}
          </div>
        </nav>
      ) : null}
    </div>
  )
}
