import { create } from 'zustand'

/** 右侧 Inspector 上下文面板标签页标识。 */
export type InspectorTab = 'persona' | 'worldbook' | 'memory' | 'params'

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
  setSidebarCollapsed: (collapsed: boolean) => void
  toggleSidebarCollapsed: () => void
  setImmersiveFocus: (focused: boolean) => void
  toggleImmersiveFocus: () => void
  setInspectorOpen: (open: boolean) => void
  toggleInspectorOpen: () => void
  setInspectorWidth: (width: number) => void
  setInspectorTab: (tab: InspectorTab) => void
  resetUiLayout: () => void
}

/**
 * C 端全局布局与沉浸专注态 Zustand Store。
 *
 * @example
 * const sidebarCollapsed = useUiStore((state) => state.sidebarCollapsed)
 */
export const useUiStore = create<UiState>((set) => ({
  sidebarCollapsed: false,
  immersiveFocus: false,
  inspectorOpen: false,
  inspectorWidth: INSPECTOR_DEFAULT_WIDTH,
  inspectorTab: 'persona',
  setSidebarCollapsed: (collapsed) => set({ sidebarCollapsed: collapsed }),
  toggleSidebarCollapsed: () => set((state) => ({ sidebarCollapsed: !state.sidebarCollapsed })),
  setImmersiveFocus: (focused) => set({ immersiveFocus: focused }),
  toggleImmersiveFocus: () => set((state) => ({ immersiveFocus: !state.immersiveFocus })),
  setInspectorOpen: (open) => set({ inspectorOpen: open }),
  toggleInspectorOpen: () => set((state) => ({ inspectorOpen: !state.inspectorOpen })),
  setInspectorWidth: (width) => set({ inspectorWidth: clampInspectorWidth(width) }),
  setInspectorTab: (tab) => set({ inspectorTab: tab }),
  resetUiLayout: () =>
    set({
      sidebarCollapsed: false,
      immersiveFocus: false,
      inspectorOpen: false,
      inspectorWidth: INSPECTOR_DEFAULT_WIDTH,
      inspectorTab: 'persona',
    }),
}))
