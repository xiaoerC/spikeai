import { StyleProvider } from '@ant-design/cssinjs'
import { QueryClientProvider } from '@tanstack/react-query'
import { App as AntdApp, theme as antdTheme, ConfigProvider } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import { useEffect } from 'react'
import { RouterProvider } from 'react-router'
import { ErrorBoundary } from '@/components/feedback/ErrorBoundary'
import { router } from '@/router'
import { appQueryClient } from '@/services/queryClient'
import { bindAdminAuthHttpInterceptors, useAdminAuthStore } from '@/stores/adminAuthStore'
import { useUiStore } from '@/stores/uiStore'

bindAdminAuthHttpInterceptors()

/** SpikeAI 管理后台根组件，装配 Tailwind CSS v4 layer 兼容的 Ant Design 5 主题、动态认证恢复与查询上下文。 */
export default function App() {
  const themeMode = useUiStore((state) => state.themeMode)
  const bootstrapSession = useAdminAuthStore((state) => state.bootstrapSession)
  const isDark = themeMode === 'dark'

  useEffect(() => {
    document.documentElement.dataset.theme = themeMode
  }, [themeMode])

  useEffect(() => {
    void bootstrapSession()
  }, [bootstrapSession])

  return (
    <StyleProvider layer>
      <QueryClientProvider client={appQueryClient}>
        <ConfigProvider
          locale={zhCN}
          button={{ autoInsertSpace: false }}
          input={{ autoComplete: 'off' }}
          textArea={{ autoComplete: 'off' }}
          theme={{
            algorithm: isDark ? antdTheme.darkAlgorithm : antdTheme.defaultAlgorithm,
            token: {
              colorPrimary: isDark ? '#f59e0b' : '#111827',
              colorTextLightSolid: isDark ? '#09090b' : '#ffffff',
              borderRadius: 8,
              fontSize: 13,
              colorBgLayout: isDark ? '#09090b' : '#f6f7f9',
              colorBgContainer: isDark ? '#121216' : '#ffffff',
              colorBgElevated: isDark ? '#18181e' : '#ffffff',
              colorText: isDark ? '#f4f4f5' : '#0f172a',
              colorTextSecondary: isDark ? '#d4d4d8' : '#334155',
            },
          }}
        >
          <AntdApp className="h-full">
            <ErrorBoundary>
              <RouterProvider router={router} />
            </ErrorBoundary>
          </AntdApp>
        </ConfigProvider>
      </QueryClientProvider>
    </StyleProvider>
  )
}
