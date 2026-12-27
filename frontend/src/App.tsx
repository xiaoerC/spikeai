import { QueryClientProvider } from '@tanstack/react-query'
import { useEffect } from 'react'
import { RouterProvider } from 'react-router'
import { Toaster } from 'sonner'
import { ErrorBoundary } from '@/components/feedback/ErrorBoundary'
import { AuthModal } from '@/features/auth/AuthModal'
import { router } from '@/router'
import { appQueryClient } from '@/services/queryClient'
import { bindAuthHttpInterceptors, useAuthStore } from '@/stores/authStore'

bindAuthHttpInterceptors()

/** 叙梦 Naro C 端根组件，装配 TanStack Query、异常边界、路由表、认证弹窗与暗黑通知容器。 */
export default function App() {
  const bootstrapSession = useAuthStore((state) => state.bootstrapSession)

  useEffect(() => {
    void bootstrapSession()
  }, [bootstrapSession])

  return (
    <QueryClientProvider client={appQueryClient}>
      <ErrorBoundary>
        <RouterProvider router={router} />
        <AuthModal />
        <Toaster theme="dark" position="top-center" richColors closeButton />
      </ErrorBoundary>
    </QueryClientProvider>
  )
}
