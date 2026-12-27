import { create } from 'zustand'
import { logoutClient, refreshClientToken } from '@/services/authApi'
import { clearAccessToken, setAccessToken, setTokenRefreshHandler, setUnauthorizedHandler } from '@/services/http'
import { clearAppQueryCache } from '@/services/queryClient'
import { fetchMyProfile } from '@/services/userWalletApi'
import type { ApiSchema } from '@/types/api'

const AUTH_STORAGE_KEY = 'spikeai_client_session_v2'

export type AuthModalMode = 'login' | 'register' | 'change-password'

interface StoredSessionTokens {
  accessToken: string
  refreshToken: string
}

function readStoredTokens(): StoredSessionTokens | null {
  if (typeof window === 'undefined') return null
  try {
    const raw = window.localStorage.getItem(AUTH_STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as Partial<StoredSessionTokens>
    if (typeof parsed.accessToken === 'string' && typeof parsed.refreshToken === 'string') {
      return { accessToken: parsed.accessToken, refreshToken: parsed.refreshToken }
    }
    return null
  } catch {
    return null
  }
}

function writeStoredTokens(tokens: StoredSessionTokens | null): void {
  if (typeof window === 'undefined') return
  try {
    if (!tokens) {
      window.localStorage.removeItem(AUTH_STORAGE_KEY)
      return
    }
    window.localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(tokens))
  } catch {
    // 浏览器隐私模式禁止写入 localStorage 时退化为纯内存会话
  }
}

export interface AuthState {
  accessToken: string | null
  refreshToken: string | null
  user: ApiSchema<'UserProfileData'> | null
  hydrated: boolean
  authModalOpen: boolean
  authModalMode: AuthModalMode
  setSession: (payload: ApiSchema<'AuthTokenData'>) => void
  setUser: (user: ApiSchema<'UserProfileData'> | null) => void
  clearSession: () => void
  bootstrapSession: () => Promise<void>
  logout: () => Promise<void>
  openAuthModal: (mode?: AuthModalMode) => void
  closeAuthModal: () => void
  setAuthModalMode: (mode: AuthModalMode) => void
}

/**
 * C 端身份认证会话与全局登录/改密弹窗状态 Store。
 * 与 `http.ts` 联动实现 401 单飞静默刷新及会话失效自动清理。
 */
export const useAuthStore = create<AuthState>((set, get) => ({
  accessToken: null,
  refreshToken: null,
  user: null,
  hydrated: false,
  authModalOpen: false,
  authModalMode: 'login',

  setSession: (payload) => {
    setAccessToken(payload.access_token)
    writeStoredTokens({
      accessToken: payload.access_token,
      refreshToken: payload.refresh_token,
    })
    set({
      accessToken: payload.access_token,
      refreshToken: payload.refresh_token,
      user: payload.user,
      hydrated: true,
      authModalOpen: false,
    })
  },

  setUser: (user) => set({ user }),

  clearSession: () => {
    clearAccessToken()
    writeStoredTokens(null)
    set({
      accessToken: null,
      refreshToken: null,
      user: null,
      hydrated: true,
    })
  },

  bootstrapSession: async () => {
    const stored = readStoredTokens()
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
      const profile = await fetchMyProfile()
      set({ user: profile, hydrated: true })
    } catch {
      get().clearSession()
    }
  },

  logout: async () => {
    const refreshToken = get().refreshToken
    try {
      await logoutClient({ refresh_token: refreshToken })
    } catch {
      // 服务端登出异常时仍确保彻底清空本地凭证与缓存
    } finally {
      get().clearSession()
      clearAppQueryCache()
    }
  },

  openAuthModal: (mode = 'login') => set({ authModalOpen: true, authModalMode: mode }),
  closeAuthModal: () => set({ authModalOpen: false }),
  setAuthModalMode: (mode) => set({ authModalMode: mode }),
}))

/**
 * 绑定 HTTP 客户端的 401 单飞刷新与会话失效清理钩子（应用启动时调用一次）。
 */
export function bindAuthHttpInterceptors(): void {
  setTokenRefreshHandler(async () => {
    const currentRefresh = useAuthStore.getState().refreshToken
    if (!currentRefresh) {
      return null
    }
    try {
      const refreshed = await refreshClientToken({ refresh_token: currentRefresh })
      useAuthStore.getState().setSession(refreshed)
      return refreshed.access_token
    } catch {
      return null
    }
  })

  setUnauthorizedHandler(() => {
    useAuthStore.getState().clearSession()
    clearAppQueryCache()
  })
}
