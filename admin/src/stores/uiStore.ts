import { create } from 'zustand'

/** 管理台主题模式（浅色云白 / 暗黑专业模式）。 */
export type AdminThemeMode = 'light' | 'dark'

export interface AdminUiState {
  sidebarCollapsed: boolean
  themeMode: AdminThemeMode
  setSidebarCollapsed: (collapsed: boolean) => void
  toggleSidebarCollapsed: () => void
  setThemeMode: (mode: AdminThemeMode) => void
  toggleThemeMode: () => void
  resetUiState: () => void
}

/**
 * 管理台布局与主题状态 Store。
 *
 * @example
 * const themeMode = useUiStore((state) => state.themeMode)
 */
export const useUiStore = create<AdminUiState>((set) => ({
  sidebarCollapsed: false,
  themeMode: 'light',
  setSidebarCollapsed: (collapsed) => set({ sidebarCollapsed: collapsed }),
  toggleSidebarCollapsed: () => set((state) => ({ sidebarCollapsed: !state.sidebarCollapsed })),
  setThemeMode: (mode) => set({ themeMode: mode }),
  toggleThemeMode: () => set((state) => ({ themeMode: state.themeMode === 'light' ? 'dark' : 'light' })),
  resetUiState: () =>
    set({
      sidebarCollapsed: false,
      themeMode: 'light',
    }),
}))
