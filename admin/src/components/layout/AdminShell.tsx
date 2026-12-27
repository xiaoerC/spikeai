import type { MenuProps } from 'antd'
import { App, Button, Dropdown, Spin, Tag } from 'antd'
import {
  BookOpen,
  Cpu,
  FileSearch,
  KeyRound,
  LayoutDashboard,
  LogOut,
  MessagesSquare,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Shield,
  ShieldCheck,
  Sun,
  UserCog,
  Users,
  Wallet,
} from 'lucide-react'
import { type ReactNode, useMemo, useState } from 'react'
import { Navigate, Outlet, useLocation, useNavigate } from 'react-router'
import { AdminChangePasswordModal } from '@/features/auth/AdminChangePasswordModal'
import { useAdminAuthStore } from '@/stores/adminAuthStore'
import { useUiStore } from '@/stores/uiStore'

interface AdminNavItem {
  id: string
  path: string
  matchPaths?: string[]
  label: string
  permissionCode: string | string[]
  icon: ReactNode
}

const ADMIN_NAV_ITEMS: ReadonlyArray<AdminNavItem> = [
  {
    id: 'dashboard',
    path: '/',
    matchPaths: ['/', '/dashboard'],
    label: '运营大盘',
    permissionCode: 'admin:dashboard:read',
    icon: <LayoutDashboard className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: 'rbac',
    path: '/rbac',
    label: '组织与权限',
    permissionCode: [
      'admin:rbac:department:read',
      'admin:rbac:role:read',
      'admin:rbac:permission:read',
      'admin:rbac:user:read',
    ],
    icon: <Shield className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: 'users',
    path: '/users',
    label: 'C 端用户治理',
    permissionCode: 'admin:user:read',
    icon: <Users className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: 'characters',
    path: '/characters',
    label: '角色卡审核',
    permissionCode: 'admin:character:read',
    icon: <ShieldCheck className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: 'chats',
    path: '/chats',
    label: '对话与分支运维',
    permissionCode: 'admin:chat:read',
    icon: <MessagesSquare className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: 'finance',
    path: '/finance',
    label: '财务与账本',
    permissionCode: 'admin:finance:read',
    icon: <Wallet className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: 'llm',
    path: '/llm',
    matchPaths: ['/llm', '/models'],
    label: '模型渠道治理',
    permissionCode: 'admin:llm:read',
    icon: <Cpu className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: 'tavern',
    path: '/tavern',
    label: '酒馆与世界书',
    permissionCode: 'admin:tavern:read',
    icon: <BookOpen className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: 'audit',
    path: '/audit-logs',
    matchPaths: ['/audit-logs', '/audit'],
    label: '安全审计日志',
    permissionCode: 'admin:audit:read',
    icon: <FileSearch className="h-4 w-4" aria-hidden="true" />,
  },
]

function isRouteActive(pathname: string, item: AdminNavItem): boolean {
  const candidates = item.matchPaths ?? [item.path]
  return candidates.some((candidate) => {
    if (candidate === '/') {
      return pathname === '/'
    }
    return pathname === candidate || pathname.startsWith(`${candidate}/`)
  })
}

/**
 * SpikeAI 运营与治理管理台主壳层。
 * 强制校验后台独立会话登录态，依据服务端下发动态 RBAC 权限过滤 9 大业务菜单，
 * 并集成顶部主题切换、管理员自主改密与安全退出闭环。
 */
export function AdminShell() {
  const { message, modal } = App.useApp()
  const location = useLocation()
  const navigate = useNavigate()

  const hydrated = useAdminAuthStore((state) => state.hydrated)
  const profile = useAdminAuthStore((state) => state.profile)
  const permissions = useAdminAuthStore((state) => state.permissions)
  const hasPermission = useAdminAuthStore((state) => state.hasPermission)
  const logout = useAdminAuthStore((state) => state.logout)

  const sidebarCollapsed = useUiStore((state) => state.sidebarCollapsed)
  const toggleSidebarCollapsed = useUiStore((state) => state.toggleSidebarCollapsed)
  const themeMode = useUiStore((state) => state.themeMode)
  const toggleThemeMode = useUiStore((state) => state.toggleThemeMode)

  const [passwordModalOpen, setPasswordModalOpen] = useState(false)

  const visibleNavItems = useMemo(() => {
    if (!profile) return []
    const owned = new Set(permissions)
    return ADMIN_NAV_ITEMS.filter((item) => {
      if (profile.is_super_admin) return true
      const required = Array.isArray(item.permissionCode) ? item.permissionCode : [item.permissionCode]
      return required.some((code) => owned.has(code))
    })
  }, [permissions, profile])

  if (!hydrated) {
    return (
      <div className="flex min-h-dvh w-full flex-col items-center justify-center gap-3 bg-[var(--sa-bg)]">
        <Spin size="large" />
        <span className="text-xs text-[var(--sa-text-muted)]">正在校验管理员会话…</span>
      </div>
    )
  }

  if (!profile) {
    return <Navigate to="/login" replace state={{ from: `${location.pathname}${location.search}` }} />
  }

  const currentNav =
    visibleNavItems.find((item) => isRouteActive(location.pathname, item)) ??
    ADMIN_NAV_ITEMS.find((item) => isRouteActive(location.pathname, item))

  const handleConfirmLogout = () => {
    modal.confirm({
      title: '确认退出运营管理台？',
      content: '退出后将吊销当前会话的后台刷新令牌并清空本地登录态。',
      okText: '安全退出',
      cancelText: '取消',
      okButtonProps: { danger: true },
      onOk: async () => {
        await logout()
        message.success('已安全退出管理后台')
        navigate('/login', { replace: true })
      },
    })
  }

  const accountMenuItems: MenuProps['items'] = [
    {
      key: 'change-password',
      label: '修改登录密码',
      icon: <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />,
      onClick: () => setPasswordModalOpen(true),
    },
    { type: 'divider' },
    {
      key: 'logout',
      label: '安全退出登录',
      danger: true,
      icon: <LogOut className="h-3.5 w-3.5" aria-hidden="true" />,
      onClick: handleConfirmLogout,
    },
  ]

  const primaryRoleLabel = profile.is_super_admin
    ? '超级管理员'
    : (profile.roles?.[0]?.name ?? (hasPermission('admin:audit:read') ? '授权运营员' : '只读访客'))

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
          {visibleNavItems.map((item) => {
            const active = isRouteActive(location.pathname, item)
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
            <h1 className="m-0 truncate text-base font-semibold text-[var(--sa-text)]">
              {currentNav?.label ?? '运营管理台'}
            </h1>
            {profile.department?.name ? <Tag>{profile.department.name}</Tag> : null}
          </div>

          <div className="flex items-center gap-2.5">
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

            <Dropdown menu={{ items: accountMenuItems }} trigger={['click']} placement="bottomRight">
              <Button
                type="default"
                size="small"
                icon={<UserCog className="h-3.5 w-3.5" aria-hidden="true" />}
                className="flex items-center gap-1.5"
              >
                <span className="max-w-28 truncate">{profile.display_name || profile.username}</span>
                <Tag color={profile.is_super_admin ? 'gold' : 'blue'} className="m-0 text-[11px]">
                  {primaryRoleLabel}
                </Tag>
              </Button>
            </Dropdown>
          </div>
        </header>

        <main className="min-w-0 flex-1 overflow-x-clip p-5 md:p-6">
          <Outlet />
        </main>
      </div>

      <AdminChangePasswordModal open={passwordModalOpen} onClose={() => setPasswordModalOpen(false)} />
    </div>
  )
}
