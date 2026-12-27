import { Button, Result } from 'antd'
import type { ReactNode } from 'react'
import { useNavigate } from 'react-router'
import { useAdminAuthStore } from '@/stores/adminAuthStore'

export interface PermissionGuardProps {
  /** 所需权限码（字符串或字符串数组）。 */
  code: string | string[]
  /** 传入多个权限码时是否要求全部拥有，默认任一满足即可。 */
  requireAll?: boolean
  /** 路由级守卫模式：缺权时展示 403 Result 卡片而非静默隐藏。 */
  mode?: 'hide' | 'page'
  fallback?: ReactNode
  children: ReactNode
}

/**
 * 动态 RBAC fail-closed 权限守卫组件（支持按钮级隐藏与路由级 403 拦截）。
 */
export function PermissionGuard({
  code,
  requireAll = false,
  mode = 'hide',
  fallback = null,
  children,
}: PermissionGuardProps) {
  const navigate = useNavigate()
  const allowed = useAdminAuthStore((state) => state.hasPermission(code, requireAll))

  if (allowed) {
    return <>{children}</>
  }

  if (mode === 'page') {
    const requiredText = Array.isArray(code) ? code.join(' / ') : code
    return (
      <div className="sa-card p-6">
        <Result
          status="403"
          title="403 · 缺少操作权限"
          subTitle={`当前管理员账号未授予所需权限码：${requiredText}`}
          extra={
            <Button type="primary" onClick={() => navigate('/')}>
              返回仪表盘
            </Button>
          }
        />
      </div>
    )
  }

  return <>{fallback}</>
}
