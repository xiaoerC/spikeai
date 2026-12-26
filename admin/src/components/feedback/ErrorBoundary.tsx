import { Button, Result, Spin } from 'antd'
import { Component, type ErrorInfo, type ReactNode } from 'react'
import { isRouteErrorResponse, useNavigate, useRouteError } from 'react-router'

function isChunkLoadError(error: unknown): boolean {
  if (!(error instanceof Error)) return false
  const msg = `${error.name} ${error.message}`.toLowerCase()
  return (
    msg.includes('failed to fetch dynamically imported module') ||
    msg.includes('chunkloaderror') ||
    msg.includes('loading chunk') ||
    msg.includes('importing a module script failed')
  )
}

/** 路由级懒加载占位组件，避免分包切换时界面抖动。 */
export function RouteSuspenseFallback() {
  return (
    <div className="flex min-h-[45vh] flex-col items-center justify-center gap-3 text-[var(--sa-text-muted)]">
      <Spin size="large" />
      <span className="text-xs">正在加载管理台页面资源…</span>
    </div>
  )
}

interface ErrorBoundaryProps {
  children: ReactNode
}

interface ErrorBoundaryState {
  hasError: boolean
  errorMessage: string
}

/**
 * 管理台运行时渲染异常边界组件，防止未捕获错误导致整页白屏。
 *
 * @example
 * <ErrorBoundary><RouterProvider router={router} /></ErrorBoundary>
 */
export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = {
    hasError: false,
    errorMessage: '',
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      errorMessage: error.message || '管理台页面渲染发生未知异常',
    }
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('SpikeAI Admin ErrorBoundary caught error:', error, info.componentStack)
  }

  private handleReload = (): void => {
    window.location.reload()
  }

  private handleReset = (): void => {
    this.setState({ hasError: false, errorMessage: '' })
    window.location.assign('/')
  }

  render(): ReactNode {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-dvh items-center justify-center bg-[var(--sa-bg)] p-6">
          <div className="sa-card w-full max-w-lg p-6">
            <Result
              status="error"
              title="管理台渲染异常"
              subTitle={this.state.errorMessage}
              extra={[
                <Button key="reload" type="primary" onClick={this.handleReload}>
                  刷新页面
                </Button>,
                <Button key="home" onClick={this.handleReset}>
                  返回系统总览
                </Button>,
              ]}
            />
          </div>
        </div>
      )
    }
    return this.props.children
  }
}

/** React Router 路由级异常降级组件。 */
export function RouteErrorFallback() {
  const error = useRouteError()
  const navigate = useNavigate()

  let title = '页面加载失败'
  let subTitle = '请检查网络连接或返回系统总览重试'
  let status: '404' | '403' | 'error' = 'error'

  const chunkError = isChunkLoadError(error)

  if (chunkError) {
    title = '页面资源已更新'
    subTitle = '检测到管理台刚完成版本发布，当前分包已过期，请刷新页面加载最新资源'
  } else if (isRouteErrorResponse(error)) {
    if (error.status === 404) {
      status = '404'
      title = '404 · 页面不存在'
      subTitle = '您访问的后台路由地址无效或已下线'
    } else if (error.status === 403) {
      status = '403'
      title = '403 · 暂无访问权限'
      subTitle = '您的当前管理员角色无权查看此页面'
    } else {
      title = `${error.status} · 请求异常`
      subTitle = error.statusText || subTitle
    }
  } else if (error instanceof Error) {
    subTitle = error.message || subTitle
  }

  return (
    <div className="flex min-h-[60vh] items-center justify-center p-6">
      <div className="sa-card w-full max-w-lg p-6">
        <Result
          status={status}
          title={title}
          subTitle={subTitle}
          extra={
            chunkError ? (
              <Button type="primary" onClick={() => window.location.reload()}>
                立即刷新
              </Button>
            ) : (
              <Button type="primary" onClick={() => navigate('/', { replace: true })}>
                返回系统总览
              </Button>
            )
          }
        />
      </div>
    </div>
  )
}
