import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import {
  Backpack,
  CalendarClock,
  Check,
  Compass,
  Flag,
  PencilLine,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  User,
  Users,
  X,
} from 'lucide-react'
import { type ReactNode, useEffect, useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton } from '@/components/primitives/Card'
import { FieldLabel, Input, Textarea } from '@/components/primitives/Input'
import {
  EventsTabView,
  InventoryTabView,
  ProtagonistTabView,
  QuestsTabView,
  RelationshipsTabView,
} from '@/features/chat-workbench/inspector/NarrativeStateListTabs'
import { fetchNarrativeState, updateNarrativeState } from '@/services/chatWorkbenchApi'
import { ApiBusinessError, extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'

type NarrativeTabKey = 'time_location' | 'protagonist' | 'relationships' | 'inventory' | 'quests' | 'events'
type TimeLocationDraft = Required<ApiSchema<'TimeLocationState'>>

const NARRATIVE_TABS: ReadonlyArray<{ key: NarrativeTabKey; label: string; icon: ReactNode }> = [
  { key: 'time_location', label: '时空', icon: <Compass className="h-3.5 w-3.5" aria-hidden="true" /> },
  { key: 'protagonist', label: '主角', icon: <User className="h-3.5 w-3.5" aria-hidden="true" /> },
  { key: 'relationships', label: '关系', icon: <Users className="h-3.5 w-3.5" aria-hidden="true" /> },
  { key: 'inventory', label: '背包', icon: <Backpack className="h-3.5 w-3.5" aria-hidden="true" /> },
  { key: 'quests', label: '任务', icon: <Flag className="h-3.5 w-3.5" aria-hidden="true" /> },
  { key: 'events', label: '事件', icon: <Sparkles className="h-3.5 w-3.5" aria-hidden="true" /> },
]

function toTimeLocationDraft(raw?: ApiSchema<'TimeLocationState'>): TimeLocationDraft {
  return {
    era: raw?.era ?? '',
    date_label: raw?.date_label ?? '',
    time_of_day: raw?.time_of_day ?? '',
    location: raw?.location ?? '',
    sub_location: raw?.sub_location ?? '',
    weather: raw?.weather ?? '',
    atmosphere: raw?.atmosphere ?? '',
  }
}

function isConflictError(error: unknown): boolean {
  if (error instanceof ApiBusinessError) {
    return error.status === 409 || error.code === 409
  }
  return axios.isAxiosError(error) && error.response?.status === 409
}

function InfoRow({ label, value }: { label: string; value?: string }) {
  return (
    <div className="flex flex-col gap-0.5 rounded-xl border border-white/[0.07] bg-white/[0.02] px-3 py-2">
      <span className="text-[11px] text-[var(--naro-text-muted)]">{label}</span>
      <span className="text-xs font-medium text-[var(--naro-text)]">{value?.trim() || '未设定'}</span>
    </div>
  )
}

export interface NarrativeStatePanelProps {
  sessionId: string
}

/**
 * 6-Tab 纯语义 RPG 叙事状态机检视器。
 * 严格纯前端语义渲染，支持时空、主角、关系、背包、任务、事件六大视图与时空就地微调。
 */
export function NarrativeStatePanel({ sessionId }: NarrativeStatePanelProps) {
  const queryClient = useQueryClient()
  const [activeTab, setActiveTab] = useState<NarrativeTabKey>('time_location')
  const [editingTime, setEditingTime] = useState(false)
  const [timeDraft, setTimeDraft] = useState<TimeLocationDraft>(() => toTimeLocationDraft())

  const stateQuery = useQuery({
    queryKey: queryKeys.narrativeState(sessionId),
    queryFn: ({ signal }) => fetchNarrativeState(sessionId, signal),
    enabled: Boolean(sessionId),
  })

  const state = stateQuery.data

  useEffect(() => {
    if (!editingTime && state) {
      setTimeDraft(toTimeLocationDraft(state.time_location))
    }
  }, [editingTime, state])

  const updateTimeMutation = useMutation({
    mutationFn: (draft: TimeLocationDraft) =>
      updateNarrativeState(sessionId, { time_location: draft, expected_version: state?.version }),
    onSuccess: (updated) => {
      queryClient.setQueryData(queryKeys.narrativeState(sessionId), updated)
      setTimeDraft(toTimeLocationDraft(updated.time_location))
      setEditingTime(false)
      toast.success('时空与环境状态已保存')
    },
    onError: (err) => {
      if (isConflictError(err)) {
        toast.error('叙事状态机版本已过期，请刷新后重试')
        return
      }
      toast.error(extractErrorMessage(err, '保存时空状态失败'))
    },
  })

  if (stateQuery.isPending) {
    return (
      <div className="flex flex-col gap-3">
        <Skeleton className="h-9 w-full" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-32 w-full" />
      </div>
    )
  }

  if (stateQuery.isError || !state) {
    return (
      <EmptyState
        icon={<ShieldAlert className="h-5 w-5" aria-hidden="true" />}
        title="叙事状态加载失败"
        description={extractErrorMessage(stateQuery.error, '暂时无法读取当前会话状态机快照。')}
        action={
          <Button variant="ghost" size="sm" onClick={() => void stateQuery.refetch()}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            重新加载
          </Button>
        }
      />
    )
  }

  const timeLocation = state.time_location
  const relationships = state.relationships ?? []
  const inventory = state.inventory ?? []
  const quests = state.quests ?? []
  const events = state.events ?? []
  const tabCounts: Partial<Record<NarrativeTabKey, number>> = {
    relationships: relationships.length,
    inventory: inventory.length,
    quests: quests.length,
    events: events.length,
  }
  const hasTimeLocationContent = Boolean(
    timeLocation?.era ||
      timeLocation?.date_label ||
      timeLocation?.time_of_day ||
      timeLocation?.location ||
      timeLocation?.sub_location ||
      timeLocation?.weather ||
      timeLocation?.atmosphere,
  )

  return (
    <div className="flex flex-col gap-3.5">
      <div className="flex items-center justify-between gap-2 rounded-xl border border-white/[0.08] bg-white/[0.02] px-3 py-2">
        <div className="flex items-center gap-2">
          <CalendarClock className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
          <span className="text-xs font-semibold tabular-nums text-[var(--naro-text)]">
            第 {state.turn_count ?? 0} 回合
          </span>
          <Badge tone="outline" className="tabular-nums">
            v{state.version ?? 1}
          </Badge>
        </div>
        <Button
          variant="subtle"
          size="sm"
          loading={stateQuery.isFetching}
          aria-label="刷新叙事状态"
          onClick={() => void stateQuery.refetch()}
          className="h-7 px-2 text-xs"
        >
          {!stateQuery.isFetching ? <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" /> : null}
          刷新
        </Button>
      </div>

      <div
        role="tablist"
        aria-label="叙事状态机分栏"
        className="grid grid-cols-3 gap-1.5 rounded-xl border border-white/[0.08] bg-[#0d0d12] p-1"
      >
        {NARRATIVE_TABS.map((tab) => {
          const active = activeTab === tab.key
          const count = tabCounts[tab.key]
          return (
            <Button
              key={tab.key}
              role="tab"
              aria-selected={active}
              variant={active ? 'ghost' : 'subtle'}
              size="sm"
              onClick={() => setActiveTab(tab.key)}
              className={cn(
                'h-8 justify-center gap-1 px-2 text-xs',
                active && 'border-amber-400/45 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
              )}
            >
              {tab.icon}
              <span>{tab.label}</span>
              {count !== undefined && count > 0 ? (
                <span className="rounded-full bg-white/[0.1] px-1.5 text-[10px] tabular-nums">{count}</span>
              ) : null}
            </Button>
          )
        })}
      </div>

      <div role="tabpanel" className="flex flex-col gap-3">
        {activeTab === 'time_location' ? (
          editingTime ? (
            <div className="flex flex-col gap-3 rounded-xl border border-amber-400/25 bg-white/[0.02] p-3">
              <div className="grid grid-cols-2 gap-2.5">
                <div className="flex flex-col gap-1">
                  <FieldLabel htmlFor="ns-era">纪元 / 时代</FieldLabel>
                  <Input
                    id="ns-era"
                    value={timeDraft.era}
                    onChange={(e) => setTimeDraft((prev) => ({ ...prev, era: e.target.value }))}
                    placeholder="如：蒸汽纪元 1894 年"
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <FieldLabel htmlFor="ns-date">剧情日期</FieldLabel>
                  <Input
                    id="ns-date"
                    value={timeDraft.date_label}
                    onChange={(e) => setTimeDraft((prev) => ({ ...prev, date_label: e.target.value }))}
                    placeholder="如：霜月十四日"
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <FieldLabel htmlFor="ns-tod">时段</FieldLabel>
                  <Input
                    id="ns-tod"
                    value={timeDraft.time_of_day}
                    onChange={(e) => setTimeDraft((prev) => ({ ...prev, time_of_day: e.target.value }))}
                    placeholder="如：深夜"
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <FieldLabel htmlFor="ns-weather">天气</FieldLabel>
                  <Input
                    id="ns-weather"
                    value={timeDraft.weather}
                    onChange={(e) => setTimeDraft((prev) => ({ ...prev, weather: e.target.value }))}
                    placeholder="如：细雨浓雾"
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <FieldLabel htmlFor="ns-loc">主地点</FieldLabel>
                  <Input
                    id="ns-loc"
                    value={timeDraft.location}
                    onChange={(e) => setTimeDraft((prev) => ({ ...prev, location: e.target.value }))}
                    placeholder="如：旧钟楼广场"
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <FieldLabel htmlFor="ns-subloc">子区域</FieldLabel>
                  <Input
                    id="ns-subloc"
                    value={timeDraft.sub_location}
                    onChange={(e) => setTimeDraft((prev) => ({ ...prev, sub_location: e.target.value }))}
                    placeholder="如：二层守灯人值班室"
                  />
                </div>
              </div>
              <div className="flex flex-col gap-1">
                <FieldLabel htmlFor="ns-atmosphere">环境氛围</FieldLabel>
                <Textarea
                  id="ns-atmosphere"
                  value={timeDraft.atmosphere}
                  onChange={(e) => setTimeDraft((prev) => ({ ...prev, atmosphere: e.target.value }))}
                  placeholder="描述空气中的光线、声音与张力氛围"
                  className="min-h-16"
                />
              </div>
              <div className="flex items-center justify-end gap-2">
                <Button variant="ghost" size="sm" onClick={() => setEditingTime(false)}>
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                  取消
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  loading={updateTimeMutation.isPending}
                  onClick={() => updateTimeMutation.mutate(timeDraft)}
                >
                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                  保存时空
                </Button>
              </div>
            </div>
          ) : (
            <div className="flex flex-col gap-2.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[var(--naro-text-secondary)]">当前时空与场景环境</span>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setTimeDraft(toTimeLocationDraft(timeLocation))
                    setEditingTime(true)
                  }}
                  className="h-7 px-2.5 text-xs"
                >
                  <PencilLine className="h-3.5 w-3.5" aria-hidden="true" />
                  微调时空
                </Button>
              </div>
              {hasTimeLocationContent ? (
                <>
                  <div className="grid grid-cols-2 gap-2">
                    <InfoRow label="纪元 / 时代" value={timeLocation?.era} />
                    <InfoRow label="剧情日期" value={timeLocation?.date_label} />
                    <InfoRow label="时段" value={timeLocation?.time_of_day} />
                    <InfoRow label="天气" value={timeLocation?.weather} />
                    <InfoRow label="主地点" value={timeLocation?.location} />
                    <InfoRow label="子区域" value={timeLocation?.sub_location} />
                  </div>
                  {timeLocation?.atmosphere ? (
                    <div className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-3">
                      <span className="text-[11px] text-[var(--naro-text-muted)]">环境氛围</span>
                      <p className="mt-1 mb-0 text-xs leading-relaxed text-[var(--naro-text-secondary)]">
                        {timeLocation.atmosphere}
                      </p>
                    </div>
                  ) : null}
                </>
              ) : (
                <EmptyState
                  icon={<Compass className="h-5 w-5" aria-hidden="true" />}
                  title="尚未记录时空环境"
                  description="随着叙事推进将自动提取当前时间、地点与天气，也可以点击上方「微调时空」手动校准。"
                  className="py-8"
                />
              )}
            </div>
          )
        ) : null}

        {activeTab === 'protagonist' ? <ProtagonistTabView protagonist={state.protagonist} /> : null}
        {activeTab === 'relationships' ? <RelationshipsTabView items={relationships} /> : null}
        {activeTab === 'inventory' ? <InventoryTabView items={inventory} /> : null}
        {activeTab === 'quests' ? <QuestsTabView items={quests} /> : null}
        {activeTab === 'events' ? <EventsTabView items={events} /> : null}
      </div>
    </div>
  )
}
