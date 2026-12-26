import { AlertTriangle, Loader2, RefreshCw } from 'lucide-react'
import { Component, type ErrorInfo, type ReactNode } from 'react'
import { isRouteErrorResponse, useNavigate, useRouteError } from 'react-router'
import { Button } from '@/components/primitives/Button'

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

/** 路由级懒加载暗夜暖金占位组件。 */
export function RouteSuspenseFallback() {
  return (
    <div className="flex min-h-[50dvh] flex-col items-center justify-center gap-3 text-[var(--naro-text-muted)]">
      <Loader2 className="h-6 w-6 animate-spin text-[var(--naro-amber)]" aria-hidden="true" />
      <span className="text-xs tracking-wide">正在加载叙梦页面资源…</span>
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
 * React 运行时渲染异常边界组件，防止未捕获渲染异常导致整页白屏。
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
      errorMessage: error.message || '页面渲染发生未知异常',
    }
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('Naro ErrorBoundary caught error:', error, info.componentStack)
  }

  private handleReload = (): void => {
    window.location.reload()
  }

  private handleResetHome = (): void => {
    this.setState({ hasError: false, errorMessage: '' })
    window.location.assign('/')
  }

  render(): ReactNode {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-dvh items-center justify-center bg-[var(--naro-bg)] p-6">
          <div className="naro-surface-card flex w-full max-w-md flex-col items-center gap-4 p-6 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--naro-amber-soft)] text-[var(--naro-amber)]">
              <AlertTriangle className="h-6 w-6" aria-hidden="true" />
            </div>
            <div className="flex flex-col gap-1.5">
              <h1 className="text-lg font-semibold text-[var(--naro-text)]">页面渲染异常</h1>
              <p className="text-xs text-[var(--naro-text-muted)]">{this.state.errorMessage}</p>
            </div>
            <div className="flex flex-wrap items-center justify-center gap-2.5">
              <Button variant="primary" onClick={this.handleReload}>
                <RefreshCw className="h-4 w-4" aria-hidden="true" />
                刷新页面
              </Button>
              <Button variant="ghost" onClick={this.handleResetHome}>
                返回首页
              </Button>
            </div>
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
  let subTitle = '请检查网络连接或返回叙梦首页重试'
  const chunkError = isChunkLoadError(error)

  if (chunkError) {
    title = '应用资源已更新'
    subTitle = '检测到页面分包版本已更新，请刷新浏览器加载最新静态资源'
  } else if (isRouteErrorResponse(error)) {
    if (error.status === 404) {
      title = '404 · 页面不存在'
      subTitle = '您访问的路径无效或已迁移'
    } else {
      title = `${error.status} · 请求异常`
      subTitle = error.statusText || subTitle
    }
  } else if (error instanceof Error) {
    subTitle = error.message || subTitle
  }

  return (
    <div className="flex min-h-[65dvh] items-center justify-center p-6">
      <div className="naro-surface-card flex w-full max-w-md flex-col items-center gap-4 p-6 text-center">
        <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--naro-amber-soft)] text-[var(--naro-amber)]">
          <AlertTriangle className="h-6 w-6" aria-hidden="true" />
        </div>
        <div className="flex flex-col gap-1.5">
          <h1 className="text-lg font-semibold text-[var(--naro-text)]">{title}</h1>
          <p className="text-xs text-[var(--naro-text-muted)]">{subTitle}</p>
        </div>
        <div className="flex items-center gap-2.5">
          {chunkError ? (
            <Button variant="primary" onClick={() => window.location.reload()}>
              立即刷新
            </Button>
          ) : (
            <Button variant="primary" onClick={() => navigate('/', { replace: true })}>
              返回首页
            </Button>
          )}
        </div>
      </div>
    </div>
  )
}
