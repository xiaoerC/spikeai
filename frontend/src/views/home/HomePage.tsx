import { useQuery } from '@tanstack/react-query'
import {
  Activity,
  BookOpen,
  Brain,
  CheckCircle2,
  Layers,
  Maximize2,
  PanelLeft,
  PanelRightOpen,
  RefreshCw,
  Server,
  Sliders,
  Sparkles,
  UserRound,
  XCircle,
} from 'lucide-react'
import type { ReactNode } from 'react'
import { toast } from 'sonner'
import { AdaptiveSheet } from '@/components/primitives/AdaptiveSheet'
import { Button } from '@/components/primitives/Button'
import { extractErrorMessage, fetchHealth, fetchReady } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { type InspectorTab, useUiStore } from '@/stores/uiStore'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'

interface TelemetryEntry {
  key: string
  value: string
}

function formatTelemetryValue(value: unknown): string {
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  if (value === null || value === undefined) return '—'
  try {
    return JSON.stringify(value)
  } catch {
    return String(value)
  }
}

function extractTelemetryPairs(payload: ApiSchema<'HealthData'> | ApiSchema<'ReadyData'>): TelemetryEntry[] {
  return Object.entries(payload).map(([key, value]) => ({
    key,
    value: formatTelemetryValue(value),
  }))
}

interface InspectorTabMeta {
  id: InspectorTab
  label: string
  icon: ReactNode
  summary: string
}

const INSPECTOR_TABS: ReadonlyArray<InspectorTabMeta> = [
  {
    id: 'persona',
    label: '人设',
    icon: <UserRound className="h-3.5 w-3.5" aria-hidden="true" />,
    summary: '挂载当前叙事会话的角色卡 V2/V3 设定、开场白与用户面具。',
  },
  {
    id: 'worldbook',
    label: '世界书',
    icon: <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />,
    summary: '展示 pgvector 混合召回命中的词条与触发优先级。',
  },
  {
    id: 'memory',
    label: '记忆',
    icon: <Brain className="h-3.5 w-3.5" aria-hidden="true" />,
    summary: '跟踪对话分支 DAG 节点摘要与长期情景记忆窗口。',
  },
  {
    id: 'params',
    label: '参数',
    icon: <Sliders className="h-3.5 w-3.5" aria-hidden="true" />,
    summary: '控制采样温度、上下文预算与流式推流速率保护。',
  },
]

const BREAKPOINT_SPECS: ReadonlyArray<{ id: string; range: string; shell: string }> = [
  { id: 'mobile', range: '< 768px', shell: '移动端底部 5-Tab 玻璃栏 + Vaul 手势 BottomSheet' },
  { id: 'tablet', range: '768px – 1279px', shell: '左侧自动收起 64px 极简图标轨 + 流体内容画布' },
  { id: 'desktop', range: '1280px – 1535px', shell: '224px 可折叠主侧栏 + Radix 右侧上下文抽屉' },
  { id: 'wide', range: '>= 1536px', shell: '宽屏多列流体画布 + 沉浸叙事专注态全幅展开' },
]

/**
 * 叙梦 Naro C 端初始入口视图。
 * 展示实时后端 `/api/v1/health` 与 `/api/v1/ready` 探针状态，并提供四断点自适应布局与检视抽屉交互。
 */
export function HomePage() {
  const sidebarCollapsed = useUiStore((state) => state.sidebarCollapsed)
  const toggleSidebarCollapsed = useUiStore((state) => state.toggleSidebarCollapsed)
  const immersiveFocus = useUiStore((state) => state.immersiveFocus)
  const toggleImmersiveFocus = useUiStore((state) => state.toggleImmersiveFocus)
  const inspectorOpen = useUiStore((state) => state.inspectorOpen)
  const setInspectorOpen = useUiStore((state) => state.setInspectorOpen)
  const inspectorTab = useUiStore((state) => state.inspectorTab)
  const setInspectorTab = useUiStore((state) => state.setInspectorTab)

  const healthQuery = useQuery({
    queryKey: queryKeys.health(),
    queryFn: ({ signal }) => fetchHealth(signal),
  })

  const readyQuery = useQuery({
    queryKey: queryKeys.ready(),
    queryFn: ({ signal }) => fetchReady(signal),
  })

  const handleRefreshProbes = async (): Promise<void> => {
    const [healthRes, readyRes] = await Promise.all([healthQuery.refetch(), readyQuery.refetch()])
    if (healthRes.isError || readyRes.isError) {
      toast.error('后端探针检测未连通，请确认 FastAPI 服务正在运行')
      return
    }
    toast.success('后端存活与就绪探针已刷新')
  }

  const healthEntries = healthQuery.data ? extractTelemetryPairs(healthQuery.data) : []
  const readyEntries = readyQuery.data ? extractTelemetryPairs(readyQuery.data) : []
  const activeTabMeta = INSPECTOR_TABS.find((tab) => tab.id === inspectorTab) ?? INSPECTOR_TABS[0]

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
      <section className="naro-surface-card relative overflow-hidden p-5 md:p-7">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
          <div className="flex min-w-0 flex-col gap-2.5">
            <div className="inline-flex w-fit items-center gap-2 rounded-full border border-amber-400/30 bg-[var(--naro-amber-soft)] px-3 py-1 text-xs font-medium text-[var(--naro-amber-bright)]">
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Obsidian Noir × Warm Amber · 四断点自适应底座</span>
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-[var(--naro-text)] md:text-3xl">
              叙梦 Naro · 沉浸式 AI 叙事社区
            </h1>
            <p className="max-w-2xl text-sm text-[var(--naro-text-secondary)]">
              基于 React 19、Tailwind CSS v4、Radix UI 与 Vaul 构建的流体自适应 C 端工作台。所有数据直连 FastAPI OpenAPI
              契约与后端实时探针，无静态模拟数据。
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <Button
              variant="primary"
              loading={healthQuery.isFetching || readyQuery.isFetching}
              onClick={() => {
                void handleRefreshProbes()
              }}
            >
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              探测后端状态
            </Button>
            <Button variant="amber" onClick={() => setInspectorOpen(true)}>
              <PanelRightOpen className="h-4 w-4" aria-hidden="true" />
              打开自适应检视器
            </Button>
            <Button variant="ghost" onClick={toggleImmersiveFocus}>
              <Maximize2 className="h-4 w-4" aria-hidden="true" />
              {immersiveFocus ? '退出专注' : '沉浸专注'}
            </Button>
          </div>
        </div>
      </section>

      <section aria-label="实时后端探针状态" className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <article className="naro-surface-card flex flex-col gap-4 p-5">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-white/[0.05] text-[var(--naro-amber-bright)]">
                <Activity className="h-4 w-4" aria-hidden="true" />
              </div>
              <div className="flex flex-col">
                <h2 className="text-sm font-semibold text-[var(--naro-text)]">存活探针 · /api/v1/health</h2>
                <span className="text-xs text-[var(--naro-text-muted)]">实时 API 网关连通状态</span>
              </div>
            </div>
            {healthQuery.isPending ? (
              <span className="rounded-full border border-white/10 bg-white/[0.05] px-2.5 py-0.5 text-xs text-[var(--naro-text-muted)]">
                探测中
              </span>
            ) : healthQuery.isError ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-red-400/30 bg-[var(--naro-danger-soft)] px-2.5 py-0.5 text-xs text-[var(--naro-danger)]">
                <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                未连通
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-400/30 bg-[var(--naro-success-soft)] px-2.5 py-0.5 text-xs text-[var(--naro-success)]">
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                {healthQuery.data.status}
              </span>
            )}
          </div>

          {healthQuery.isError ? (
            <p className="rounded-xl border border-red-400/20 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-200">
              {extractErrorMessage(healthQuery.error, '暂未检测到后端响应')}
            </p>
          ) : (
            <dl className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {healthEntries.map((entry) => (
                <div
                  key={entry.key}
                  className="flex flex-col gap-0.5 rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2"
                >
                  <dt className="text-[11px] uppercase tracking-wider text-[var(--naro-text-muted)]">{entry.key}</dt>
                  <dd className="m-0 break-all font-mono text-xs text-[var(--naro-text)]">{entry.value}</dd>
                </div>
              ))}
            </dl>
          )}
        </article>

        <article className="naro-surface-card flex flex-col gap-4 p-5">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-white/[0.05] text-[var(--naro-amber-bright)]">
                <Server className="h-4 w-4" aria-hidden="true" />
              </div>
              <div className="flex flex-col">
                <h2 className="text-sm font-semibold text-[var(--naro-text)]">就绪探针 · /api/v1/ready</h2>
                <span className="text-xs text-[var(--naro-text-muted)]">数据库与缓存依赖健康度</span>
              </div>
            </div>
            {readyQuery.isPending ? (
              <span className="rounded-full border border-white/10 bg-white/[0.05] px-2.5 py-0.5 text-xs text-[var(--naro-text-muted)]">
                探测中
              </span>
            ) : readyQuery.isError ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-red-400/30 bg-[var(--naro-danger-soft)] px-2.5 py-0.5 text-xs text-[var(--naro-danger)]">
                <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                未就绪
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-400/30 bg-[var(--naro-success-soft)] px-2.5 py-0.5 text-xs text-[var(--naro-success)]">
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                {readyQuery.data.status}
              </span>
            )}
          </div>

          {readyQuery.isError ? (
            <p className="rounded-xl border border-red-400/20 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-200">
              {extractErrorMessage(readyQuery.error, '暂未检测到就绪探针响应')}
            </p>
          ) : (
            <dl className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {readyEntries.map((entry) => (
                <div
                  key={entry.key}
                  className="flex flex-col gap-0.5 rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2"
                >
                  <dt className="text-[11px] uppercase tracking-wider text-[var(--naro-text-muted)]">{entry.key}</dt>
                  <dd className="m-0 break-all font-mono text-xs text-[var(--naro-text)]">{entry.value}</dd>
                </div>
              ))}
            </dl>
          )}
        </article>
      </section>

      <section aria-label="四断点自适应矩阵" className="naro-surface-card flex flex-col gap-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Layers className="h-4 w-4 text-[var(--naro-amber)]" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-[var(--naro-text)]">四断点流体壳层与交互原语</h2>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="ghost" size="sm" onClick={toggleSidebarCollapsed}>
              <PanelLeft className="h-3.5 w-3.5" aria-hidden="true" />
              {sidebarCollapsed ? '桌面侧栏：已折叠 (64px)' : '桌面侧栏：展开 (224px)'}
            </Button>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {BREAKPOINT_SPECS.map((spec) => (
            <div
              key={spec.id}
              className="flex flex-col gap-1.5 rounded-xl border border-white/[0.07] bg-white/[0.02] p-3.5"
            >
              <span className="font-mono text-xs font-semibold text-[var(--naro-amber-bright)]">{spec.range}</span>
              <p className="m-0 text-xs leading-relaxed text-[var(--naro-text-secondary)]">{spec.shell}</p>
            </div>
          ))}
        </div>
      </section>

      <AdaptiveSheet
        open={inspectorOpen}
        onOpenChange={setInspectorOpen}
        title="上下文检视器 · AdaptiveSheet"
        description="桌面端呈现 Radix UI 玻璃抽屉，移动端自动切换 Vaul 手势 BottomSheet。"
      >
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-4 gap-1.5 rounded-xl border border-white/[0.08] bg-white/[0.03] p-1">
            {INSPECTOR_TABS.map((tab) => {
              const active = tab.id === inspectorTab
              return (
                <Button
                  key={tab.id}
                  variant="subtle"
                  size="sm"
                  onClick={() => setInspectorTab(tab.id)}
                  className={cn(
                    'h-8 px-2 text-xs',
                    active && 'bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
                  )}
                >
                  {tab.icon}
                  <span>{tab.label}</span>
                </Button>
              )
            })}
          </div>

          <div className="rounded-xl border border-white/[0.08] bg-white/[0.02] p-4">
            <div className="mb-1.5 flex items-center gap-2 text-sm font-medium text-[var(--naro-text)]">
              {activeTabMeta.icon}
              <span>{activeTabMeta.label}模块契约</span>
            </div>
            <p className="m-0 text-xs leading-relaxed text-[var(--naro-text-secondary)]">{activeTabMeta.summary}</p>
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2">
            <Button variant="ghost" size="sm" onClick={() => setInspectorOpen(false)}>
              关闭
            </Button>
          </div>
        </div>
      </AdaptiveSheet>
    </div>
  )
}
