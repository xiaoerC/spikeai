import type { TabsProps } from 'antd'
import { Button, Result, Tabs, Tag } from 'antd'
import { Building2, Lock, Shield, ShieldCheck, Users } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router'
import { AdminUsersTab } from '@/features/rbac/AdminUsersTab'
import { DepartmentsTab } from '@/features/rbac/DepartmentsTab'
import { PermissionsTab } from '@/features/rbac/PermissionsTab'
import { RolesTab } from '@/features/rbac/RolesTab'
import { useAdminAuthStore } from '@/stores/adminAuthStore'

export type RbacTabKey = 'departments' | 'roles' | 'permissions' | 'users'

export interface RbacPageProps {
  defaultTab?: RbacTabKey
}

/**
 * 动态 RBAC 组织架构、角色授权与管理员账号治理中心。
 * 按当前管理员实时权限码 fail-closed 装配可见页签；全部无权时拦截为 403 提示卡片。
 */
export function RbacPage({ defaultTab }: RbacPageProps) {
  const navigate = useNavigate()
  const canReadDepartments = useAdminAuthStore((state) => state.hasPermission('admin:rbac:department:read'))
  const canReadRoles = useAdminAuthStore((state) => state.hasPermission('admin:rbac:role:read'))
  const canReadPermissions = useAdminAuthStore((state) => state.hasPermission('admin:rbac:permission:read'))
  const canReadUsers = useAdminAuthStore((state) => state.hasPermission('admin:rbac:user:read'))

  const [selectedTab, setSelectedTab] = useState<RbacTabKey | undefined>(defaultTab)

  useEffect(() => {
    if (defaultTab) {
      setSelectedTab(defaultTab)
    }
  }, [defaultTab])

  const tabItems = useMemo<NonNullable<TabsProps['items']>>(() => {
    const items: NonNullable<TabsProps['items']> = []
    if (canReadDepartments) {
      items.push({
        key: 'departments',
        label: (
          <span className="inline-flex items-center gap-1.5">
            <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
            <span>部门管理</span>
          </span>
        ),
        children: <DepartmentsTab />,
      })
    }
    if (canReadRoles) {
      items.push({
        key: 'roles',
        label: (
          <span className="inline-flex items-center gap-1.5">
            <Shield className="h-3.5 w-3.5" aria-hidden="true" />
            <span>角色与授权</span>
          </span>
        ),
        children: <RolesTab />,
      })
    }
    if (canReadPermissions) {
      items.push({
        key: 'permissions',
        label: (
          <span className="inline-flex items-center gap-1.5">
            <Lock className="h-3.5 w-3.5" aria-hidden="true" />
            <span>权限目录</span>
          </span>
        ),
        children: <PermissionsTab />,
      })
    }
    if (canReadUsers) {
      items.push({
        key: 'users',
        label: (
          <span className="inline-flex items-center gap-1.5">
            <Users className="h-3.5 w-3.5" aria-hidden="true" />
            <span>管理员账号</span>
          </span>
        ),
        children: <AdminUsersTab />,
      })
    }
    return items
  }, [canReadDepartments, canReadPermissions, canReadRoles, canReadUsers])

  const resolvedActiveKey = useMemo<RbacTabKey | undefined>(() => {
    if (tabItems.length === 0) return undefined
    if (selectedTab && tabItems.some((item) => item.key === selectedTab)) {
      return selectedTab
    }
    if (defaultTab && tabItems.some((item) => item.key === defaultTab)) {
      return defaultTab
    }
    return tabItems[0].key as RbacTabKey
  }, [defaultTab, selectedTab, tabItems])

  if (tabItems.length === 0) {
    return (
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-4">
        <div className="sa-card p-6">
          <Result
            status="403"
            title="403 · 无权访问动态权限治理中心"
            subTitle="当前管理员账号未授予部门、角色、权限目录或管理员账号任一只读权限码（admin:rbac:*:read）。"
            extra={
              <Button type="primary" onClick={() => navigate('/')}>
                返回运营大盘
              </Button>
            }
          />
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto flex w-full max-w-[1600px] min-w-0 flex-col gap-5">
      <section className="sa-card flex flex-wrap items-center justify-between gap-4 p-5">
        <div className="flex min-w-0 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
            <h2 className="m-0 text-base font-semibold text-[var(--sa-text)]">动态权限与组织架构治理 (RBAC)</h2>
            <Tag color="gold">Fail-Closed 权限控制</Tag>
          </div>
          <p className="m-0 text-xs text-[var(--sa-text-muted)]">
            统一维护后台多级组织部门、动态角色权限集合、只读权限目录树及管理员账号安全策略。
          </p>
        </div>
      </section>

      <section className="sa-card min-w-0 p-4">
        <Tabs
          activeKey={resolvedActiveKey}
          items={tabItems}
          onChange={(nextKey) => setSelectedTab(nextKey as RbacTabKey)}
        />
      </section>
    </div>
  )
}
