import { QueryClientProvider } from '@tanstack/react-query'
import { RouterProvider } from 'react-router'
import { Toaster } from 'sonner'
import { ErrorBoundary } from '@/components/feedback/ErrorBoundary'
import { router } from '@/router'
import { appQueryClient } from '@/services/queryClient'

/** 叙梦 Naro C 端根组件，装配 TanStack Query、异常边界、路由表与暗黑 Sonner 通知容器。 */
export default function App() {
  return (
    <QueryClientProvider client={appQueryClient}>
      <ErrorBoundary>
        <RouterProvider router={router} />
        <Toaster theme="dark" position="top-center" richColors closeButton />
      </ErrorBoundary>
    </QueryClientProvider>
  )
}
