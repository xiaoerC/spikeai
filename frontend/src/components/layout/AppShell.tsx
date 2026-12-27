import { useQuery } from '@tanstack/react-query'
import {
  BookOpen,
  Coins,
  Compass,
  History,
  LogIn,
  Maximize2,
  MessageSquare,
  Minimize2,
  PanelLeftClose,
  PanelLeftOpen,
  PanelRightOpen,
  Search,
  Settings,
  Sparkles,
  Tags,
  Trophy,
  User,
} from 'lucide-react'
import { type ReactNode, useCallback, useEffect, useState } from 'react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router'
import { SearchCommandModal } from '@/components/layout/SearchCommandModal'
import { UserPreferencesModal } from '@/components/layout/UserPreferencesModal'
import { Button } from '@/components/primitives/Button'
import { queryKeys } from '@/services/queryKeys'
import { fetchWalletBalance } from '@/services/userWalletApi'
import { useAuthStore } from '@/stores/authStore'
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
  { id: 'studio', label: '创作', path: '/studio', icon: <Sparkles className="h-4 w-4" aria-hidden="true" /> },
  { id: 'history', label: '历史', path: '/history', icon: <History className="h-4 w-4" aria-hidden="true" /> },
  { id: 'profile', label: '我的', path: '/profile', icon: <User className="h-4 w-4" aria-hidden="true" /> },
]

const DISCOVERY_NAV_ITEMS: ReadonlyArray<NavItem> = [
  { id: 'leaderboards', label: '榜单', path: '/leaderboards', icon: <Trophy className="h-4 w-4" aria-hidden="true" /> },
  { id: 'tags', label: '题材', path: '/tags', icon: <Tags className="h-4 w-4" aria-hidden="true" /> },
  { id: 'plaza', label: '设定广场', path: '/plaza', icon: <BookOpen className="h-4 w-4" aria-hidden="true" /> },
]

function isNavItemActive(pathname: string, itemPath: string): boolean {
  if (itemPath === '/') {
    return pathname === '/'
  }
  if (itemPath === '/history') {
    return (
      pathname === '/history' ||
      pathname.startsWith('/history/') ||
      pathname === '/character-cards' ||
      pathname.startsWith('/character-cards/')
    )
  }
  return pathname === itemPath || pathname.startsWith(`${itemPath}/`)
}

function isChatSessionRoute(pathname: string): boolean {
  return /^\/chat\/[^/]+/.test(pathname)
}

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) {
    return false
  }
  const tagName = target.tagName
  if (tagName === 'INPUT' || tagName === 'TEXTAREA' || tagName === 'SELECT') {
    return true
  }
  return target.isContentEditable || Boolean(target.closest('[contenteditable="true"]'))
}

function formatStarCoins(amount: number): string {
  return Number.isFinite(amount) ? Math.max(0, Math.round(amount)).toLocaleString('zh-CN') : '0'
}

/**
 * 叙梦 Naro 四断点自适应暗夜暖金主壳层：
 * - `< 768px`：顶部品牌、偏好与账号栏 + 底部固定安全区玻璃导航栏
 * - `768px–1279px`：左侧自动收起为 `64px` 图标轨
 * - `>= 1280px`：左侧 `224px` 可折叠导航栏（折叠后 `64px`），进入 `/chat/:sessionId` 剧场时默认收敛为 `64px` 专注图标轨并支持临时展开
 * - 支持键盘 `/` 唤起全局命令搜索弹窗、全局偏好设置弹窗以及沉浸专注态全画幅展开
 */
export function AppShell() {
  const location = useLocation()
  const navigate = useNavigate()
  const inChatSession = isChatSessionRoute(location.pathname)
  const chatSessionRouteKey = `${location.pathname}:${location.key}`
  const [expandedChatRouteKey, setExpandedChatRouteKey] = useState<string | null>(null)

  const sidebarCollapsed = useUiStore((state) => state.sidebarCollapsed)
  const toggleSidebarCollapsed = useUiStore((state) => state.toggleSidebarCollapsed)
  const immersiveFocus = useUiStore((state) => state.immersiveFocus)
  const toggleImmersiveFocus = useUiStore((state) => state.toggleImmersiveFocus)
  const toggleInspectorOpen = useUiStore((state) => state.toggleInspectorOpen)
  const searchCommandOpen = useUiStore((state) => state.searchCommandOpen)
  const setSearchCommandOpen = useUiStore((state) => state.setSearchCommandOpen)
  const preferencesOpen = useUiStore((state) => state.preferencesOpen)
  const setPreferencesOpen = useUiStore((state) => state.setPreferencesOpen)

  const user = useAuthStore((state) => state.user)
  const authModalOpen = useAuthStore((state) => state.authModalOpen)
  const openAuthModal = useAuthStore((state) => state.openAuthModal)

  const walletQuery = useQuery({
    queryKey: queryKeys.wallet(),
    queryFn: ({ signal }) => fetchWalletBalance(signal),
    enabled: Boolean(user),
  })

  const starCoins = walletQuery.data?.star_coins ?? user?.star_coins ?? 0
  const userInitial = (user?.username?.trim().slice(0, 1) || '梦').toUpperCase()
  const chatSidebarExpanded = inChatSession && expandedChatRouteKey === chatSessionRouteKey
  const effectiveSidebarCollapsed = inChatSession ? !chatSidebarExpanded : sidebarCollapsed

  const handleToggleSidebar = useCallback(() => {
    if (inChatSession) {
      setExpandedChatRouteKey((prev) => (prev === chatSessionRouteKey ? null : chatSessionRouteKey))
      return
    }
    toggleSidebarCollapsed()
  }, [chatSessionRouteKey, inChatSession, toggleSidebarCollapsed])

  useEffect(() => {
    const handleGlobalKeyDown = (event: KeyboardEvent) => {
      if (event.key !== '/' || event.ctrlKey || event.metaKey || event.altKey) {
        return
      }
      if (authModalOpen || searchCommandOpen || preferencesOpen || isEditableTarget(event.target)) {
        return
      }
      event.preventDefault()
      event.stopPropagation()
      setSearchCommandOpen(true)
    }

    window.addEventListener('keydown', handleGlobalKeyDown)
    return () => {
      window.removeEventListener('keydown', handleGlobalKeyDown)
    }
  }, [authModalOpen, preferencesOpen, searchCommandOpen, setSearchCommandOpen])

  return (
    <div className="naro-ambient-aura flex min-h-dvh w-full bg-[var(--naro-bg)] text-[var(--naro-text)]">
      {!immersiveFocus ? (
        <aside
          aria-label="主导航侧边栏"
          data-rail-mode={effectiveSidebarCollapsed ? 'icon' : 'expanded'}
          className={cn(
            'hidden md:sticky md:top-0 md:flex md:h-dvh md:shrink-0 md:flex-col',
            'border-r border-white/[0.08] bg-[var(--naro-sidebar)] transition-[width] duration-200 overscroll-contain',
            effectiveSidebarCollapsed ? 'md:w-16 xl:w-16' : 'md:w-16 xl:w-56',
          )}
        >
          <div
            className={cn(
              'flex h-14 items-center gap-2 border-b border-white/[0.06] px-3',
              effectiveSidebarCollapsed ? 'justify-center' : 'justify-between',
            )}
          >
            <Link
              to="/"
              className={cn(
                'flex min-w-0 items-center gap-2.5 rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400/60',
                effectiveSidebarCollapsed && 'xl:hidden',
              )}
            >
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-amber-400/30 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]">
                <Sparkles className="h-4 w-4" aria-hidden="true" />
              </div>
              <div className={cn('hidden min-w-0 flex-col', effectiveSidebarCollapsed ? 'xl:hidden' : 'xl:flex')}>
                <span className="truncate text-sm font-semibold tracking-tight text-[var(--naro-text)]">叙梦 Naro</span>
                <span className="truncate text-[11px] text-[var(--naro-text-muted)]">Obsidian Narrative</span>
              </div>
            </Link>
            <Button
              variant="subtle"
              size="icon"
              aria-label={effectiveSidebarCollapsed ? '展开侧边栏' : '折叠侧边栏'}
              className="hidden h-8 w-8 shrink-0 xl:inline-flex"
              onClick={handleToggleSidebar}
            >
              {effectiveSidebarCollapsed ? (
                <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
              ) : (
                <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
              )}
            </Button>
          </div>

          <div className="border-b border-white/[0.06] p-2.5">
            <Button
              variant="ghost"
              size="md"
              aria-label="全局快捷搜索（按 / 键）"
              onClick={() => setSearchCommandOpen(true)}
              className={cn(
                'h-9 w-full justify-center border-white/[0.08] bg-white/[0.03] px-2.5 text-[var(--naro-text-secondary)]',
                !effectiveSidebarCollapsed && 'xl:justify-between xl:px-3',
              )}
            >
              <span className="inline-flex min-w-0 items-center gap-2">
                <Search className="h-3.5 w-3.5 shrink-0 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                <span className={cn('hidden truncate text-xs', !effectiveSidebarCollapsed && 'xl:inline')}>
                  搜索角色
                </span>
              </span>
              <kbd
                className={cn(
                  'hidden rounded-md border border-white/[0.12] bg-white/[0.05] px-1.5 py-0.5 font-mono text-[10px] text-[var(--naro-text-muted)]',
                  !effectiveSidebarCollapsed && 'xl:inline-block',
                )}
              >
                /
              </kbd>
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
                    !effectiveSidebarCollapsed && 'xl:justify-start xl:px-3',
                    active &&
                      'border border-amber-400/25 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)] hover:bg-amber-500/20',
                  )}
                >
                  {item.icon}
                  <span className={cn('hidden truncate text-sm', !effectiveSidebarCollapsed && 'xl:inline')}>
                    {item.label}
                  </span>
                </Button>
              )
            })}
            <div className="my-1.5 border-t border-white/[0.06] pt-2">
              <div
                className={cn(
                  'hidden px-3 pb-1 text-[10px] font-medium tracking-wider text-[var(--naro-text-muted)]',
                  !effectiveSidebarCollapsed && 'xl:block',
                )}
              >
                社区探索
              </div>
              <div className="flex flex-col gap-1">
                {DISCOVERY_NAV_ITEMS.map((item) => {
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
                        'h-9 w-full justify-center px-2.5',
                        !effectiveSidebarCollapsed && 'xl:justify-start xl:px-3',
                        active &&
                          'border border-amber-400/25 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)] hover:bg-amber-500/20',
                      )}
                    >
                      {item.icon}
                      <span className={cn('hidden truncate text-xs', !effectiveSidebarCollapsed && 'xl:inline')}>
                        {item.label}
                      </span>
                    </Button>
                  )
                })}
              </div>
            </div>
          </nav>

          <div className="flex flex-col gap-2 border-t border-white/[0.06] p-2.5">
            <div className="flex flex-col gap-1">
              <Button
                variant="subtle"
                size="md"
                aria-label="打开检视面板"
                onClick={toggleInspectorOpen}
                className={cn(
                  'h-9 w-full justify-center px-2.5',
                  !effectiveSidebarCollapsed && 'xl:justify-start xl:px-3',
                )}
              >
                <PanelRightOpen className="h-4 w-4" aria-hidden="true" />
                <span className={cn('hidden truncate text-xs', !effectiveSidebarCollapsed && 'xl:inline')}>
                  上下文检视
                </span>
              </Button>
              <Button
                variant="subtle"
                size="md"
                aria-label="进入沉浸专注模式"
                onClick={toggleImmersiveFocus}
                className={cn(
                  'h-9 w-full justify-center px-2.5',
                  !effectiveSidebarCollapsed && 'xl:justify-start xl:px-3',
                )}
              >
                <Maximize2 className="h-4 w-4" aria-hidden="true" />
                <span className={cn('hidden truncate text-xs', !effectiveSidebarCollapsed && 'xl:inline')}>
                  沉浸专注
                </span>
              </Button>
              <Button
                variant="subtle"
                size="md"
                aria-label="全局偏好设置"
                onClick={() => setPreferencesOpen(true)}
                className={cn(
                  'h-9 w-full justify-center px-2.5',
                  !effectiveSidebarCollapsed && 'xl:justify-start xl:px-3',
                )}
              >
                <Settings className="h-4 w-4" aria-hidden="true" />
                <span className={cn('hidden truncate text-xs', !effectiveSidebarCollapsed && 'xl:inline')}>
                  全局设置
                </span>
              </Button>
            </div>

            <div className="border-t border-white/[0.06] pt-2">
              {user ? (
                <Button
                  variant="ghost"
                  size="md"
                  aria-label={`进入个人中心：${user.username}，星元余额 ${formatStarCoins(starCoins)}`}
                  onClick={() => navigate('/profile')}
                  className={cn(
                    'h-auto w-full justify-center rounded-xl border-white/[0.08] bg-white/[0.03] px-2 py-2',
                    !effectiveSidebarCollapsed && 'xl:justify-start xl:px-2.5',
                  )}
                >
                  <div className="flex h-7 w-7 shrink-0 items-center justify-center overflow-hidden rounded-full border border-amber-400/35 bg-[var(--naro-amber-soft)] text-xs font-semibold text-[var(--naro-amber-bright)]">
                    {user.avatar_url ? (
                      <img src={user.avatar_url} alt={user.username} className="h-full w-full object-cover" />
                    ) : (
                      <span>{userInitial}</span>
                    )}
                  </div>
                  <div
                    className={cn(
                      'hidden min-w-0 flex-1 flex-col items-start gap-0.5 text-left',
                      !effectiveSidebarCollapsed && 'xl:flex',
                    )}
                  >
                    <span className="max-w-full truncate text-xs font-medium text-[var(--naro-text)]">
                      {user.username}
                    </span>
                    <span className="inline-flex items-center gap-1 text-[11px] font-medium tabular-nums text-[var(--naro-amber-bright)]">
                      <Coins className="h-3 w-3 shrink-0" aria-hidden="true" />
                      <span>{formatStarCoins(starCoins)}</span>
                    </span>
                  </div>
                </Button>
              ) : (
                <Button
                  variant="primary"
                  size="md"
                  aria-label="登录或注册"
                  onClick={() => openAuthModal('login')}
                  className={cn('h-9 w-full justify-center px-2', !effectiveSidebarCollapsed && 'xl:px-3')}
                >
                  <LogIn className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span className={cn('hidden truncate text-xs', !effectiveSidebarCollapsed && 'xl:inline')}>
                    登录 / 注册
                  </span>
                </Button>
              )}
            </div>
          </div>
        </aside>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        {!immersiveFocus ? (
          <header className="sticky top-0 z-30 flex h-13 items-center justify-between gap-2 border-b border-white/[0.08] bg-[#09090b]/90 px-3.5 backdrop-blur-xl md:hidden">
            <Link
              to="/"
              className="flex min-w-0 items-center gap-2 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400/60"
            >
              <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-amber-400/30 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]">
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              </div>
              <span className="truncate text-sm font-semibold tracking-tight text-[var(--naro-text)]">叙梦 Naro</span>
            </Link>
            <div className="flex shrink-0 items-center gap-1.5">
              {user ? (
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label={`进入个人中心：${user.username}，星元余额 ${formatStarCoins(starCoins)}`}
                  onClick={() => navigate('/profile')}
                  className="h-8 max-w-44 gap-1.5 rounded-full border-amber-400/25 bg-[var(--naro-amber-soft)] px-2.5 text-xs"
                >
                  <Coins className="h-3.5 w-3.5 shrink-0 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                  <span className="font-semibold tabular-nums text-[var(--naro-amber-bright)]">
                    {formatStarCoins(starCoins)}
                  </span>
                  <span className="truncate text-[var(--naro-text)]">{user.username}</span>
                </Button>
              ) : (
                <Button variant="primary" size="sm" onClick={() => openAuthModal('login')} className="h-8 rounded-full">
                  登录 / 注册
                </Button>
              )}
              <Button
                variant="subtle"
                size="icon"
                aria-label="全局偏好设置"
                onClick={() => setPreferencesOpen(true)}
                className="h-8 w-8"
              >
                <Settings className="h-4 w-4" aria-hidden="true" />
              </Button>
              <Button
                variant="subtle"
                size="icon"
                aria-label="切换沉浸专注"
                onClick={toggleImmersiveFocus}
                className="h-8 w-8"
              >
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
          className="fixed inset-x-0 bottom-0 z-40 border-t border-white/[0.08] bg-[#0c0c10]/92 pb-[env(safe-area-inset-bottom)] backdrop-blur-xl md:hidden"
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

      <SearchCommandModal open={searchCommandOpen} onOpenChange={setSearchCommandOpen} />
      <UserPreferencesModal open={preferencesOpen} onOpenChange={setPreferencesOpen} />
    </div>
  )
}
