import { beforeEach, describe, expect, it } from 'vitest'
import { useUiStore } from './uiStore'

describe('admin uiStore', () => {
  beforeEach(() => {
    useUiStore.getState().resetUiState()
  })

  it('toggles sidebar collapsed state', () => {
    expect(useUiStore.getState().sidebarCollapsed).toBe(false)

    useUiStore.getState().toggleSidebarCollapsed()
    expect(useUiStore.getState().sidebarCollapsed).toBe(true)

    useUiStore.getState().setSidebarCollapsed(false)
    expect(useUiStore.getState().sidebarCollapsed).toBe(false)
  })

  it('switches and resets theme mode', () => {
    expect(useUiStore.getState().themeMode).toBe('light')

    useUiStore.getState().toggleThemeMode()
    expect(useUiStore.getState().themeMode).toBe('dark')

    useUiStore.getState().setThemeMode('light')
    expect(useUiStore.getState().themeMode).toBe('light')

    useUiStore.getState().setSidebarCollapsed(true)
    useUiStore.getState().setThemeMode('dark')
    useUiStore.getState().resetUiState()

    expect(useUiStore.getState().sidebarCollapsed).toBe(false)
    expect(useUiStore.getState().themeMode).toBe('light')
  })
})
