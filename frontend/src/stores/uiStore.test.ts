import { beforeEach, describe, expect, it } from 'vitest'
import { INSPECTOR_DEFAULT_WIDTH, INSPECTOR_MAX_WIDTH, INSPECTOR_MIN_WIDTH, useUiStore } from './uiStore'

describe('frontend uiStore', () => {
  beforeEach(() => {
    useUiStore.getState().resetUiLayout()
  })

  it('toggles sidebar collapsed and immersive focus states', () => {
    expect(useUiStore.getState().sidebarCollapsed).toBe(false)
    expect(useUiStore.getState().immersiveFocus).toBe(false)

    useUiStore.getState().toggleSidebarCollapsed()
    expect(useUiStore.getState().sidebarCollapsed).toBe(true)

    useUiStore.getState().setSidebarCollapsed(false)
    expect(useUiStore.getState().sidebarCollapsed).toBe(false)

    useUiStore.getState().toggleImmersiveFocus()
    expect(useUiStore.getState().immersiveFocus).toBe(true)

    useUiStore.getState().setImmersiveFocus(false)
    expect(useUiStore.getState().immersiveFocus).toBe(false)
  })

  it('manages inspector visibility, active tab, and width clamping', () => {
    expect(useUiStore.getState().inspectorOpen).toBe(false)
    expect(useUiStore.getState().inspectorWidth).toBe(INSPECTOR_DEFAULT_WIDTH)
    expect(useUiStore.getState().inspectorTab).toBe('persona')

    useUiStore.getState().toggleInspectorOpen()
    expect(useUiStore.getState().inspectorOpen).toBe(true)

    useUiStore.getState().setInspectorTab('worldbook')
    expect(useUiStore.getState().inspectorTab).toBe('worldbook')

    useUiStore.getState().setInspectorWidth(120)
    expect(useUiStore.getState().inspectorWidth).toBe(INSPECTOR_MIN_WIDTH)

    useUiStore.getState().setInspectorWidth(999)
    expect(useUiStore.getState().inspectorWidth).toBe(INSPECTOR_MAX_WIDTH)

    useUiStore.getState().setInspectorWidth(384.4)
    expect(useUiStore.getState().inspectorWidth).toBe(384)

    useUiStore.getState().setInspectorWidth(Number.NaN)
    expect(useUiStore.getState().inspectorWidth).toBe(INSPECTOR_DEFAULT_WIDTH)
  })

  it('resets all layout fields back to defaults', () => {
    useUiStore.getState().setSidebarCollapsed(true)
    useUiStore.getState().setImmersiveFocus(true)
    useUiStore.getState().setInspectorOpen(true)
    useUiStore.getState().setInspectorWidth(420)
    useUiStore.getState().setInspectorTab('memory')

    useUiStore.getState().resetUiLayout()

    expect(useUiStore.getState().sidebarCollapsed).toBe(false)
    expect(useUiStore.getState().immersiveFocus).toBe(false)
    expect(useUiStore.getState().inspectorOpen).toBe(false)
    expect(useUiStore.getState().inspectorWidth).toBe(INSPECTOR_DEFAULT_WIDTH)
    expect(useUiStore.getState().inspectorTab).toBe('persona')
  })
})
