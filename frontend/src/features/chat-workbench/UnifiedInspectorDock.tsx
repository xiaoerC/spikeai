import { BookOpen, GitBranch, Layers, ScrollText, Sliders, Sparkles, UserRound, X } from 'lucide-react'
import { type ReactNode, type PointerEvent as ReactPointerEvent, useLayoutEffect, useRef } from 'react'
import { AdaptiveSheet, useMediaQuery } from '@/components/primitives/AdaptiveSheet'
import { Button } from '@/components/primitives/Button'
import { BranchManagerPanel } from '@/features/chat-workbench/dag/BranchManagerPanel'
import { ModMatrixTab } from '@/features/chat-workbench/ecosystem/ModMatrixTab'
import { TavernPresetTab } from '@/features/chat-workbench/ecosystem/TavernPresetTab'
import { WorldBookInspectorTab } from '@/features/chat-workbench/ecosystem/WorldBookInspectorTab'
import { CharacterInfoTab } from '@/features/chat-workbench/inspector/CharacterInfoTab'
import { ControlPanelEditor } from '@/features/chat-workbench/inspector/ControlPanelEditor'
import { NarrativeStatePanel } from '@/features/chat-workbench/inspector/NarrativeStatePanel'
import { type InspectorTab, useUiStore } from '@/stores/uiStore'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'

interface WorkbenchTabMeta {
  id: InspectorTab
  label: string
  icon: ReactNode
}

const WORKBENCH_TABS: ReadonlyArray<WorkbenchTabMeta> = [
  { id: 'state', label: '状态', icon: <Sparkles className="h-3.5 w-3.5" aria-hidden="true" /> },
  { id: 'control', label: '主控', icon: <Sliders className="h-3.5 w-3.5" aria-hidden="true" /> },
  { id: 'tree', label: '分支', icon: <GitBranch className="h-3.5 w-3.5" aria-hidden="true" /> },
  { id: 'worldbook', label: '世界书', icon: <BookOpen className="h-3.5 w-3.5" aria-hidden="true" /> },
  { id: 'mods', label: 'Mod', icon: <Layers className="h-3.5 w-3.5" aria-hidden="true" /> },
  { id: 'tavern', label: '酒馆', icon: <ScrollText className="h-3.5 w-3.5" aria-hidden="true" /> },
  { id: 'persona', label: '档案', icon: <UserRound className="h-3.5 w-3.5" aria-hidden="true" /> },
]

function normalizeWorkbenchTab(tab: InspectorTab): InspectorTab {
  if (tab === 'memory') return 'tree'
  if (tab === 'params') return 'control'
  return tab
}

export interface UnifiedInspectorDockProps {
  sessionId: string
  characterId: string
  characterBrief?: ApiSchema<'CharacterBriefData'> | null
  mountedWorldbookIds: string[]
  activePresetId: string | null
  onUpdateMountedIds: (nextIds: string[]) => Promise<void>
  onSelectPreset: (presetId: string | null) => Promise<void>
  onBranchChanged: (branchId: string) => void
}

/**
 * 统一右侧工作台 Inspector：
 * - 桌面 `>= 1024px` 渲染为可拖拽调宽的常驻右侧 Docked 面板；
 * - 平板与移动端 `< 1024px` 渲染为 `AdaptiveSheet`（平板侧抽屉 / 移动 Vaul 手势 BottomSheet）。
 */
export function UnifiedInspectorDock({
  sessionId,
  characterId,
  characterBrief,
  mountedWorldbookIds,
  activePresetId,
  onUpdateMountedIds,
  onSelectPreset,
  onBranchChanged,
}: UnifiedInspectorDockProps) {
  const isDesktopDock = useMediaQuery('(min-width: 1024px)')
  const inspectorOpen = useUiStore((s) => s.inspectorOpen)
  const setInspectorOpen = useUiStore((s) => s.setInspectorOpen)
  const inspectorWidth = useUiStore((s) => s.inspectorWidth)
  const setInspectorWidth = useUiStore((s) => s.setInspectorWidth)
  const rawTab = useUiStore((s) => s.inspectorTab)
  const setInspectorTab = useUiStore((s) => s.setInspectorTab)

  const activeTab = normalizeWorkbenchTab(rawTab)
  const dockRef = useRef<HTMLElement | null>(null)
  const dragOriginRef = useRef<{ startX: number; startWidth: number } | null>(null)

  useLayoutEffect(() => {
    if (!isDesktopDock || !inspectorOpen || !dockRef.current) {
      return
    }
    dockRef.current.style.width = `${inspectorWidth}px`
  }, [inspectorWidth, inspectorOpen, isDesktopDock])

  const handleResizePointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    event.preventDefault()
    dragOriginRef.current = { startX: event.clientX, startWidth: inspectorWidth }
    const handleMove = (moveEvt: PointerEvent) => {
      const origin = dragOriginRef.current
      if (!origin) return
      const delta = origin.startX - moveEvt.clientX
      setInspectorWidth(origin.startWidth + delta)
    }
    const handleUp = () => {
      dragOriginRef.current = null
      window.removeEventListener('pointermove', handleMove)
      window.removeEventListener('pointerup', handleUp)
    }
    window.addEventListener('pointermove', handleMove)
    window.addEventListener('pointerup', handleUp)
  }

  const renderActiveContent = () => {
    if (activeTab === 'state') {
      return <NarrativeStatePanel sessionId={sessionId} />
    }
    if (activeTab === 'control') {
      return <ControlPanelEditor sessionId={sessionId} />
    }
    if (activeTab === 'tree') {
      return <BranchManagerPanel sessionId={sessionId} onBranchChanged={onBranchChanged} />
    }
    if (activeTab === 'worldbook') {
      return (
        <WorldBookInspectorTab
          sessionId={sessionId}
          characterId={characterId}
          mountedWorldbookIds={mountedWorldbookIds}
          onUpdateMountedIds={onUpdateMountedIds}
        />
      )
    }
    if (activeTab === 'mods') {
      return <ModMatrixTab sessionId={sessionId} />
    }
    if (activeTab === 'tavern') {
      return <TavernPresetTab sessionId={sessionId} activePresetId={activePresetId} onSelectPreset={onSelectPreset} />
    }
    return <CharacterInfoTab characterId={characterId} characterBrief={characterBrief} />
  }

  const tabHeader = (
    <div
      role="tablist"
      aria-label="叙事工作台检视标签"
      className="grid grid-cols-4 gap-1 rounded-xl border border-white/[0.08] bg-white/[0.03] p-1 sm:grid-cols-7 lg:grid-cols-4"
    >
      {WORKBENCH_TABS.map((tab) => {
        const selected = tab.id === activeTab
        return (
          <Button
            key={tab.id}
            variant="subtle"
            size="sm"
            role="tab"
            aria-selected={selected}
            onClick={() => setInspectorTab(tab.id)}
            className={cn(
              'h-8 px-1.5 text-[11px] font-medium',
              selected && 'border border-amber-400/25 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
            )}
          >
            {tab.icon}
            <span className="truncate">{tab.label}</span>
          </Button>
        )
      })}
    </div>
  )

  if (isDesktopDock) {
    if (!inspectorOpen) {
      return null
    }

    return (
      <aside
        ref={dockRef}
        aria-label="统一右侧叙事检视工作台"
        className="relative flex h-full shrink-0 flex-col border-l border-white/[0.08] bg-[#0e0e13]"
      >
        <div
          role="separator"
          aria-orientation="vertical"
          aria-label="拖拽调整检视面板宽度"
          onPointerDown={handleResizePointerDown}
          className="absolute inset-y-0 left-0 z-20 w-1.5 cursor-col-resize transition-colors hover:bg-amber-400/40"
        />

        <div className="flex items-center justify-between gap-2 border-b border-white/[0.08] px-4 py-3">
          <div className="flex min-w-0 items-center gap-2">
            <Sparkles className="h-4 w-4 shrink-0 text-[var(--naro-amber-bright)]" aria-hidden="true" />
            <span className="truncate text-sm font-semibold text-[var(--naro-text)]">叙事工作台</span>
          </div>
          <Button variant="subtle" size="icon" aria-label="收起检视工作台" onClick={() => setInspectorOpen(false)}>
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>

        <div className="border-b border-white/[0.06] px-3 py-2.5">{tabHeader}</div>

        <div className="min-h-0 flex-1 overflow-y-auto px-3.5 py-3.5">{renderActiveContent()}</div>
      </aside>
    )
  }

  return (
    <AdaptiveSheet
      open={inspectorOpen}
      onOpenChange={setInspectorOpen}
      title="叙事工作台 · Inspector"
      description="统一管理状态机、主控变量、剧情分支树、世界书、Mod 与酒馆预设。"
    >
      <div className="flex flex-col gap-4">
        {tabHeader}
        <div className="min-w-0">{renderActiveContent()}</div>
      </div>
    </AdaptiveSheet>
  )
}
