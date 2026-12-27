import { create } from 'zustand'

/** 右侧统一 Inspector 工作台标签页标识。 */
export type InspectorTab =
  | 'persona'
  | 'state'
  | 'control'
  | 'tree'
  | 'worldbook'
  | 'mods'
  | 'tavern'
  | 'memory'
  | 'params'

/** 默认内容分区偏好（全年龄剧情 / 全部内容 / 仅成人绅士）。 */
export type ContentZonePreference = 'story' | 'all' | 'nsfw'

/** 对话阅读字号档位。 */
export type ReaderFontScale = 'compact' | 'standard' | 'comfortable'

/** 剧场背景遮罩浓度档位。 */
export type BackdropDimmerLevel = 'soft' | 'balanced' | 'deep'

export interface UserPreferences {
  contentZone: ContentZonePreference
  readerFontScale: ReaderFontScale
  backdropDimmer: BackdropDimmerLevel
  autoPlayTts: boolean
}

const PREFS_STORAGE_KEY = 'naro_user_preferences_v2'

export const DEFAULT_USER_PREFERENCES: UserPreferences = {
  contentZone: 'all',
  readerFontScale: 'standard',
  backdropDimmer: 'balanced',
  autoPlayTts: false,
}

function readStoredPreferences(): UserPreferences {
  if (typeof window === 'undefined') return DEFAULT_USER_PREFERENCES
  try {
    const raw = window.localStorage.getItem(PREFS_STORAGE_KEY)
    if (!raw) return DEFAULT_USER_PREFERENCES
    const parsed = JSON.parse(raw) as Partial<UserPreferences>
    return {
      contentZone:
        parsed.contentZone === 'story' || parsed.contentZone === 'all' || parsed.contentZone === 'nsfw'
          ? parsed.contentZone
          : DEFAULT_USER_PREFERENCES.contentZone,
      readerFontScale:
        parsed.readerFontScale === 'compact' ||
        parsed.readerFontScale === 'standard' ||
        parsed.readerFontScale === 'comfortable'
          ? parsed.readerFontScale
          : DEFAULT_USER_PREFERENCES.readerFontScale,
      backdropDimmer:
        parsed.backdropDimmer === 'soft' || parsed.backdropDimmer === 'balanced' || parsed.backdropDimmer === 'deep'
          ? parsed.backdropDimmer
          : DEFAULT_USER_PREFERENCES.backdropDimmer,
      autoPlayTts: typeof parsed.autoPlayTts === 'boolean' ? parsed.autoPlayTts : DEFAULT_USER_PREFERENCES.autoPlayTts,
    }
  } catch {
    return DEFAULT_USER_PREFERENCES
  }
}

function persistPreferences(prefs: UserPreferences): void {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(PREFS_STORAGE_KEY, JSON.stringify(prefs))
  } catch {
    // 浏览器隐私模式下退化为纯内存偏好
  }
}

export const INSPECTOR_MIN_WIDTH = 280
export const INSPECTOR_MAX_WIDTH = 480
export const INSPECTOR_DEFAULT_WIDTH = 340

function clampInspectorWidth(width: number): number {
  if (!Number.isFinite(width)) {
    return INSPECTOR_DEFAULT_WIDTH
  }
  return Math.min(INSPECTOR_MAX_WIDTH, Math.max(INSPECTOR_MIN_WIDTH, Math.round(width)))
}

export interface UiState {
  sidebarCollapsed: boolean
  immersiveFocus: boolean
  inspectorOpen: boolean
  inspectorWidth: number
  inspectorTab: InspectorTab
  preferencesOpen: boolean
  searchCommandOpen: boolean
  preferences: UserPreferences
  setSidebarCollapsed: (collapsed: boolean) => void
  toggleSidebarCollapsed: () => void
  setImmersiveFocus: (focused: boolean) => void
  toggleImmersiveFocus: () => void
  setInspectorOpen: (open: boolean) => void
  toggleInspectorOpen: () => void
  setInspectorWidth: (width: number) => void
  setInspectorTab: (tab: InspectorTab) => void
  setPreferencesOpen: (open: boolean) => void
  setSearchCommandOpen: (open: boolean) => void
  updatePreferences: (patch: Partial<UserPreferences>) => void
  resetPreferences: () => void
  resetUiLayout: () => void
}

/**
 * C 端全局布局、沉浸专注态、全局弹窗与用户持久化偏好 Zustand Store。
 */
export const useUiStore = create<UiState>((set) => ({
  sidebarCollapsed: false,
  immersiveFocus: false,
  inspectorOpen: false,
  inspectorWidth: INSPECTOR_DEFAULT_WIDTH,
  inspectorTab: 'persona',
  preferencesOpen: false,
  searchCommandOpen: false,
  preferences: readStoredPreferences(),
  setSidebarCollapsed: (collapsed) => set({ sidebarCollapsed: collapsed }),
  toggleSidebarCollapsed: () => set((state) => ({ sidebarCollapsed: !state.sidebarCollapsed })),
  setImmersiveFocus: (focused) => set({ immersiveFocus: focused }),
  toggleImmersiveFocus: () => set((state) => ({ immersiveFocus: !state.immersiveFocus })),
  setInspectorOpen: (open) => set({ inspectorOpen: open }),
  toggleInspectorOpen: () => set((state) => ({ inspectorOpen: !state.inspectorOpen })),
  setInspectorWidth: (width) => set({ inspectorWidth: clampInspectorWidth(width) }),
  setInspectorTab: (tab) => set({ inspectorTab: tab }),
  setPreferencesOpen: (open) => set({ preferencesOpen: open }),
  setSearchCommandOpen: (open) => set({ searchCommandOpen: open }),
  updatePreferences: (patch) =>
    set((state) => {
      const next = { ...state.preferences, ...patch }
      persistPreferences(next)
      return { preferences: next }
    }),
  resetPreferences: () =>
    set(() => {
      persistPreferences(DEFAULT_USER_PREFERENCES)
      return { preferences: DEFAULT_USER_PREFERENCES }
    }),
  resetUiLayout: () =>
    set({
      sidebarCollapsed: false,
      immersiveFocus: false,
      inspectorOpen: false,
      inspectorWidth: INSPECTOR_DEFAULT_WIDTH,
      inspectorTab: 'persona',
      preferencesOpen: false,
      searchCommandOpen: false,
    }),
}))
