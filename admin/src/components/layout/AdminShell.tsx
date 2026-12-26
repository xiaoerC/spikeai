import { Button, Tag } from 'antd'
import {
  Cpu,
  FileSearch,
  LayoutDashboard,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  ShieldCheck,
  Sun,
  Users,
} from 'lucide-react'
import type { ReactNode } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router'
import { useUiStore } from '@/stores/uiStore'

interface AdminNavItem {
  id: string
  path: string
  label: string
  icon: ReactNode
}

const ADMIN_NAV_ITEMS: ReadonlyArray<AdminNavItem> = [
  { id: 'dashboard', path: '/', label: '系统总览', icon: <LayoutDashboard className="h-4 w-4" aria-hidden="true" /> },
  {
    id: 'characters',
    path: '/characters',
    label: '角色卡审核',
    icon: <ShieldCheck className="h-4 w-4" aria-hidden="true" />,
  },
  { id: 'users', path: '/users', label: '用户与钱包', icon: <Users className="h-4 w-4" aria-hidden="true" /> },
  { id: 'models', path: '/models', label: '模型网关', icon: <Cpu className="h-4 w-4" aria-hidden="true" /> },
  { id: 'audit', path: '/audit-logs', label: '审计日志', icon: <FileSearch className="h-4 w-4" aria-hidden="true" /> },
]

function isRouteActive(pathname: string, itemPath: string): boolean {
  if (itemPath === '/') {
    return pathname === '/'
  }
  return pathname === itemPath || pathname.startsWith(`${itemPath}/`)
}

/**
 * SpikeAI 运营与治理管理台主壳层（Ant Design Pro 风格）。
 * 提供可折叠侧边栏、顶部状态栏、明暗主题切换与流体工作区容器。
 */
export function AdminShell() {
  const location = useLocation()
  const navigate = useNavigate()
  const sidebarCollapsed = useUiStore((state) => state.sidebarCollapsed)
  const toggleSidebarCollapsed = useUiStore((state) => state.toggleSidebarCollapsed)
  const themeMode = useUiStore((state) => state.themeMode)
  const toggleThemeMode = useUiStore((state) => state.toggleThemeMode)

  const currentNav = ADMIN_NAV_ITEMS.find((item) => isRouteActive(location.pathname, item.path)) ?? ADMIN_NAV_ITEMS[0]

  return (
    <div className="flex min-h-dvh w-full bg-[var(--sa-bg)] text-[var(--sa-text)]">
      <aside
        aria-label="管理后台侧边导航"
        className={`sticky top-0 flex h-dvh shrink-0 flex-col border-r border-[var(--sa-border)] bg-[var(--sa-sidebar)] transition-[width] duration-200 overscroll-contain ${
          sidebarCollapsed ? 'w-16' : 'w-56'
        }`}
      >
        <div className="flex h-14 items-center gap-2.5 border-b border-[var(--sa-border)] px-3.5">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--sa-accent-soft)] font-bold text-[var(--sa-accent)]">
            S
          </div>
          {!sidebarCollapsed ? (
            <div className="flex min-w-0 flex-col">
              <span className="truncate text-sm font-semibold text-[var(--sa-text)]">SpikeAI Admin</span>
              <span className="truncate text-[11px] text-[var(--sa-text-muted)]">运营与治理管理台</span>
            </div>
          ) : null}
        </div>

        <nav aria-label="后台功能菜单" className="flex flex-1 flex-col gap-1 overflow-y-auto p-2.5">
          {ADMIN_NAV_ITEMS.map((item) => {
            const active = isRouteActive(location.pathname, item.path)
            return (
              <Button
                key={item.id}
                type={active ? 'primary' : 'text'}
                block
                onClick={() => navigate(item.path)}
                aria-current={active ? 'page' : undefined}
                aria-label={item.label}
                className={`flex h-9 items-center gap-2.5 ${sidebarCollapsed ? 'justify-center px-0' : 'justify-start px-3'}`}
              >
                {item.icon}
                {!sidebarCollapsed ? <span className="truncate">{item.label}</span> : null}
              </Button>
            )
          })}
        </nav>

        <div className="border-t border-[var(--sa-border)] p-2.5">
          <Button
            type="text"
            block
            onClick={toggleSidebarCollapsed}
            aria-label={sidebarCollapsed ? '展开侧边栏' : '收起侧边栏'}
            className={`flex h-9 items-center gap-2 ${sidebarCollapsed ? 'justify-center px-0' : 'justify-start px-3'}`}
          >
            {sidebarCollapsed ? (
              <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
            ) : (
              <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
            )}
            {!sidebarCollapsed ? <span className="text-xs">收起菜单</span> : null}
          </Button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-4 border-b border-[var(--sa-border)] bg-[var(--sa-surface)] px-5">
          <div className="flex min-w-0 items-center gap-2.5">
            <h1 className="m-0 truncate text-base font-semibold text-[var(--sa-text)]">{currentNav.label}</h1>
            <Tag color="gold">v2 Base</Tag>
          </div>
          <div className="flex items-center gap-2">
            <Button
              type="default"
              size="small"
              onClick={toggleThemeMode}
              icon={
                themeMode === 'dark' ? (
                  <Sun className="h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  <Moon className="h-3.5 w-3.5" aria-hidden="true" />
                )
              }
            >
              {themeMode === 'dark' ? '浅色' : '暗黑'}
            </Button>
          </div>
        </header>

        <main className="min-w-0 flex-1 overflow-x-clip p-5 md:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
