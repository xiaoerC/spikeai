import { create } from 'zustand'
import { fetchAdminMe, logoutAdmin, refreshAdminTokens } from '@/services/adminAuthApi'
import { clearAccessToken, setAccessToken, setTokenRefreshHandler, setUnauthorizedHandler } from '@/services/http'
import { clearAppQueryCache } from '@/services/queryClient'
import type { ApiSchema } from '@/types/api'

const ADMIN_SESSION_STORAGE_KEY = 'spikeai_admin_session_v2'

interface StoredAdminTokens {
  accessToken: string
  refreshToken: string
}

function readStoredAdminTokens(): StoredAdminTokens | null {
  if (typeof window === 'undefined') return null
  try {
    const raw = window.localStorage.getItem(ADMIN_SESSION_STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as Partial<StoredAdminTokens>
    if (typeof parsed.accessToken === 'string' && typeof parsed.refreshToken === 'string') {
      return { accessToken: parsed.accessToken, refreshToken: parsed.refreshToken }
    }
    return null
  } catch {
    return null
  }
}

function writeStoredAdminTokens(tokens: StoredAdminTokens | null): void {
  if (typeof window === 'undefined') return
  try {
    if (!tokens) {
      window.localStorage.removeItem(ADMIN_SESSION_STORAGE_KEY)
      return
    }
    window.localStorage.setItem(ADMIN_SESSION_STORAGE_KEY, JSON.stringify(tokens))
  } catch {
    // 浏览器隐私模式受限时退化为纯内存会话
  }
}

export interface AdminAuthState {
  accessToken: string | null
  refreshToken: string | null
  profile: ApiSchema<'AdminProfileOut'> | null
  permissions: string[]
  menus: ApiSchema<'AdminMenuNode'>[]
  hydrated: boolean
  setLoginSession: (payload: ApiSchema<'AdminLoginResponse'>) => void
  setMePayload: (payload: ApiSchema<'AdminMeResponse'>) => void
  setTokensOnly: (pair: ApiSchema<'AdminTokenPair'>) => void
  clearSession: () => void
  bootstrapSession: () => Promise<void>
  logout: () => Promise<void>
  hasPermission: (code: string | string[], requireAll?: boolean) => boolean
}

/**
 * 运营管理后台独立认证会话与动态 RBAC 权限 Store。
 * 存储键与鉴权路径与 C 端物理隔离，权限判定严格执行 fail-closed（仅超级管理员豁免）。
 */
export const useAdminAuthStore = create<AdminAuthState>((set, get) => ({
  accessToken: null,
  refreshToken: null,
  profile: null,
  permissions: [],
  menus: [],
  hydrated: false,

  setLoginSession: (payload) => {
    setAccessToken(payload.access_token)
    writeStoredAdminTokens({
      accessToken: payload.access_token,
      refreshToken: payload.refresh_token,
    })
    set({
      accessToken: payload.access_token,
      refreshToken: payload.refresh_token,
      profile: payload.admin,
      permissions: payload.permissions ?? [],
      menus: payload.menus ?? [],
      hydrated: true,
    })
  },

  setMePayload: (payload) => {
    set({
      profile: payload.profile,
      permissions: payload.permissions ?? [],
      menus: payload.menus ?? [],
      hydrated: true,
    })
  },

  setTokensOnly: (pair) => {
    setAccessToken(pair.access_token)
    writeStoredAdminTokens({
      accessToken: pair.access_token,
      refreshToken: pair.refresh_token,
    })
    set({
      accessToken: pair.access_token,
      refreshToken: pair.refresh_token,
    })
  },

  clearSession: () => {
    clearAccessToken()
    writeStoredAdminTokens(null)
    set({
      accessToken: null,
      refreshToken: null,
      profile: null,
      permissions: [],
      menus: [],
      hydrated: true,
    })
  },

  bootstrapSession: async () => {
    const stored = readStoredAdminTokens()
    if (!stored) {
      set({ hydrated: true })
      return
    }
    setAccessToken(stored.accessToken)
    set({
      accessToken: stored.accessToken,
      refreshToken: stored.refreshToken,
    })
    try {
      const me = await fetchAdminMe()
      get().setMePayload(me)
    } catch {
      get().clearSession()
    }
  },

  logout: async () => {
    const currentRefresh = get().refreshToken
    try {
      await logoutAdmin({ refresh_token: currentRefresh })
    } catch {
      // 服务端登出异常时仍确保彻底清空本地管理凭证与缓存
    } finally {
      get().clearSession()
      clearAppQueryCache()
    }
  },

  hasPermission: (code, requireAll = false) => {
    const { profile, permissions } = get()
    if (!profile) return false
    if (profile.is_super_admin) return true
    const required = Array.isArray(code) ? code : [code]
    if (required.length === 0) return true
    const owned = new Set(permissions)
    return requireAll ? required.every((c) => owned.has(c)) : required.some((c) => owned.has(c))
  },
}))

/** 绑定管理台 HTTP 客户端的 401 单飞刷新与会话失效清理钩子。 */
export function bindAdminAuthHttpInterceptors(): void {
  setTokenRefreshHandler(async () => {
    const currentRefresh = useAdminAuthStore.getState().refreshToken
    if (!currentRefresh) return null
    try {
      const pair = await refreshAdminTokens({ refresh_token: currentRefresh })
      useAdminAuthStore.getState().setTokensOnly(pair)
      return pair.access_token
    } catch {
      return null
    }
  })

  setUnauthorizedHandler(() => {
    useAdminAuthStore.getState().clearSession()
    clearAppQueryCache()
  })
}
