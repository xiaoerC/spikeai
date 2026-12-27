import { beforeEach, describe, expect, it } from 'vitest'
import { useAdminAuthStore } from './adminAuthStore'

describe('adminAuthStore fail-closed RBAC', () => {
  beforeEach(() => {
    useAdminAuthStore.getState().clearSession()
  })

  it('denies all permissions when unauthenticated', () => {
    expect(useAdminAuthStore.getState().hasPermission('admin:dashboard:read')).toBe(false)
    expect(useAdminAuthStore.getState().hasPermission(['admin:finance:adjust'])).toBe(false)
  })

  it('checks explicit permission codes for normal admins and exempts super admins', () => {
    useAdminAuthStore.getState().setMePayload({
      profile: {
        id: '11111111-1111-4111-8111-111111111111',
        username: 'ops_auditor',
        email: 'audit@example.com',
        display_name: '审计员',
        is_super_admin: false,
        status: 'active',
        created_at: '2026-12-20T00:00:00Z',
      },
      permissions: ['admin:dashboard:read', 'admin:audit:read'],
      menus: [],
      roles: [],
    })

    expect(useAdminAuthStore.getState().hasPermission('admin:audit:read')).toBe(true)
    expect(useAdminAuthStore.getState().hasPermission('admin:finance:adjust')).toBe(false)
    expect(useAdminAuthStore.getState().hasPermission(['admin:audit:read', 'admin:finance:adjust'], true)).toBe(false)
    expect(useAdminAuthStore.getState().hasPermission(['admin:audit:read', 'admin:finance:adjust'], false)).toBe(true)

    useAdminAuthStore.getState().setMePayload({
      profile: {
        id: '22222222-2222-4222-8222-222222222222',
        username: 'superadmin',
        email: 'root@example.com',
        display_name: '超管',
        is_super_admin: true,
        status: 'active',
        created_at: '2026-12-20T00:00:00Z',
      },
      permissions: [],
      menus: [],
      roles: [],
    })
    expect(useAdminAuthStore.getState().hasPermission('admin:finance:refund')).toBe(true)
  })
})
