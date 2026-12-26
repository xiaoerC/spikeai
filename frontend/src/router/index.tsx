import { type ComponentType, Suspense } from 'react'
import { createBrowserRouter, Navigate } from 'react-router'
import { RouteErrorFallback, RouteSuspenseFallback } from '@/components/feedback/ErrorBoundary'
import { AppShell } from '@/components/layout/AppShell'
import { HomePage } from '@/views/home/HomePage'

function withSuspense(Page: ComponentType) {
  return (
    <Suspense fallback={<RouteSuspenseFallback />}>
      <Page />
    </Suspense>
  )
}

/** C 端主应用 React Router 7 路由表。 */
export const router = createBrowserRouter([
  {
    path: '/',
    element: <AppShell />,
    errorElement: <RouteErrorFallback />,
    children: [
      { index: true, element: withSuspense(HomePage) },
      { path: 'chat', element: withSuspense(HomePage) },
      { path: 'studio', element: withSuspense(HomePage) },
      { path: 'feed', element: withSuspense(HomePage) },
      { path: 'profile', element: withSuspense(HomePage) },
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
])
