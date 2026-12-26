import { type ComponentType, Suspense } from 'react'
import { createBrowserRouter, Navigate } from 'react-router'
import { RouteErrorFallback, RouteSuspenseFallback } from '@/components/feedback/ErrorBoundary'
import { AdminShell } from '@/components/layout/AdminShell'
import { DashboardPage } from '@/views/dashboard/DashboardPage'

function withSuspense(Page: ComponentType) {
  return (
    <Suspense fallback={<RouteSuspenseFallback />}>
      <Page />
    </Suspense>
  )
}

/** 管理后台 React Router 7 路由装配表。 */
export const router = createBrowserRouter([
  {
    path: '/',
    element: <AdminShell />,
    errorElement: <RouteErrorFallback />,
    children: [
      { index: true, element: withSuspense(DashboardPage) },
      { path: 'characters', element: withSuspense(DashboardPage) },
      { path: 'users', element: withSuspense(DashboardPage) },
      { path: 'models', element: withSuspense(DashboardPage) },
      { path: 'audit-logs', element: withSuspense(DashboardPage) },
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
])
