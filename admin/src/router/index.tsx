import { type ComponentType, lazy, Suspense } from 'react'
import { createBrowserRouter, Navigate } from 'react-router'
import { PermissionGuard } from '@/components/auth/PermissionGuard'
import { RouteErrorFallback, RouteSuspenseFallback } from '@/components/feedback/ErrorBoundary'
import { AdminShell } from '@/components/layout/AdminShell'

const AdminLoginPage = lazy(() =>
  import('@/features/auth/AdminLoginPage').then((mod) => ({ default: mod.AdminLoginPage })),
)
const AdminDashboardPage = lazy(() =>
  import('@/features/dashboard/AdminDashboardPage').then((mod) => ({ default: mod.AdminDashboardPage })),
)
const RbacPage = lazy(() => import('@/features/rbac/RbacPage').then((mod) => ({ default: mod.RbacPage })))
const CUsersPage = lazy(() => import('@/features/c-users/CUsersPage').then((mod) => ({ default: mod.CUsersPage })))
const CharactersReviewPage = lazy(() =>
  import('@/features/characters/CharactersReviewPage').then((mod) => ({ default: mod.CharactersReviewPage })),
)
const ChatOpsPage = lazy(() => import('@/features/chat-ops/ChatOpsPage').then((mod) => ({ default: mod.ChatOpsPage })))
const FinancePage = lazy(() => import('@/features/finance/FinancePage').then((mod) => ({ default: mod.FinancePage })))
const LLMProvidersPage = lazy(() =>
  import('@/features/llm/LLMProvidersPage').then((mod) => ({ default: mod.LLMProvidersPage })),
)
const TavernOpsPage = lazy(() =>
  import('@/features/tavern/TavernOpsPage').then((mod) => ({ default: mod.TavernOpsPage })),
)
const AuditLogsPage = lazy(() =>
  import('@/features/audit/AuditLogsPage').then((mod) => ({ default: mod.AuditLogsPage })),
)

const RBAC_READ_CODES = [
  'admin:rbac:department:read',
  'admin:rbac:role:read',
  'admin:rbac:permission:read',
  'admin:rbac:user:read',
]

function withSuspense(Page: ComponentType) {
  return (
    <Suspense fallback={<RouteSuspenseFallback />}>
      <Page />
    </Suspense>
  )
}

function withProtectedRoute(Page: ComponentType, permissionCode: string | string[]) {
  return (
    <PermissionGuard code={permissionCode} mode="page">
      <Suspense fallback={<RouteSuspenseFallback />}>
        <Page />
      </Suspense>
    </PermissionGuard>
  )
}

function withRbacTab(defaultTab: 'departments' | 'roles' | 'permissions' | 'users', permissionCode: string | string[]) {
  return (
    <PermissionGuard code={permissionCode} mode="page">
      <Suspense fallback={<RouteSuspenseFallback />}>
        <RbacPage defaultTab={defaultTab} />
      </Suspense>
    </PermissionGuard>
  )
}

/**
 * 运营管理后台 React Router 7 全量路由装配表。
 * 所有业务子路由均由 `AdminShell` 登录态守卫与路由级 `<PermissionGuard mode="page">` 实施双层 fail-closed 鉴权。
 */
export const router = createBrowserRouter([
  {
    path: '/login',
    element: withSuspense(AdminLoginPage),
    errorElement: <RouteErrorFallback />,
  },
  {
    path: '/',
    element: <AdminShell />,
    errorElement: <RouteErrorFallback />,
    children: [
      { index: true, element: withProtectedRoute(AdminDashboardPage, 'admin:dashboard:read') },
      { path: 'dashboard', element: withProtectedRoute(AdminDashboardPage, 'admin:dashboard:read') },
      { path: 'rbac', element: withRbacTab('departments', RBAC_READ_CODES) },
      { path: 'rbac/departments', element: withRbacTab('departments', 'admin:rbac:department:read') },
      { path: 'rbac/roles', element: withRbacTab('roles', 'admin:rbac:role:read') },
      { path: 'rbac/permissions', element: withRbacTab('permissions', 'admin:rbac:permission:read') },
      { path: 'rbac/users', element: withRbacTab('users', 'admin:rbac:user:read') },
      { path: 'users', element: withProtectedRoute(CUsersPage, 'admin:user:read') },
      { path: 'characters', element: withProtectedRoute(CharactersReviewPage, 'admin:character:read') },
      { path: 'chats', element: withProtectedRoute(ChatOpsPage, 'admin:chat:read') },
      { path: 'finance', element: withProtectedRoute(FinancePage, 'admin:finance:read') },
      { path: 'llm', element: withProtectedRoute(LLMProvidersPage, 'admin:llm:read') },
      { path: 'models', element: withProtectedRoute(LLMProvidersPage, 'admin:llm:read') },
      { path: 'tavern', element: withProtectedRoute(TavernOpsPage, 'admin:tavern:read') },
      { path: 'audit-logs', element: withProtectedRoute(AuditLogsPage, 'admin:audit:read') },
      { path: 'audit', element: withProtectedRoute(AuditLogsPage, 'admin:audit:read') },
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
])
