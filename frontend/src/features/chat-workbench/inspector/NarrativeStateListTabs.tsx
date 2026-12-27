import { Backpack, Flag, Sparkles, User, Users } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { Badge, type BadgeTone, EmptyState } from '@/components/primitives/Card'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'

const QUEST_STATUS_META: Record<NonNullable<ApiSchema<'QuestItem'>['status']>, { label: string; tone: BadgeTone }> = {
  active: { label: '进行中', tone: 'amber' },
  completed: { label: '已完成', tone: 'success' },
  failed: { label: '已失败', tone: 'danger' },
  paused: { label: '已暂停', tone: 'neutral' },
}

const STANCE_META: Record<string, { label: string; tone: BadgeTone }> = {
  friendly: { label: '友善', tone: 'success' },
  allied: { label: '同盟', tone: 'success' },
  trust: { label: '信任', tone: 'success' },
  devoted: { label: '羁绊深厚', tone: 'amber' },
  neutral: { label: '中立', tone: 'neutral' },
  cautious: { label: '戒备', tone: 'amber' },
  suspicious: { label: '怀疑', tone: 'amber' },
  hostile: { label: '敌对', tone: 'danger' },
  enemy: { label: '宿敌', tone: 'danger' },
}

const INVENTORY_CATEGORY_LABELS: Record<string, string> = {
  item: '道具',
  equipment: '装备',
  weapon: '武器',
  clue: '线索',
  consumable: '消耗品',
  key: '关键物',
}

function resolveStanceMeta(stance?: string): { label: string; tone: BadgeTone } {
  const normalized = (stance ?? 'neutral').trim().toLowerCase()
  return STANCE_META[normalized] ?? { label: stance?.trim() || '中立', tone: 'neutral' }
}

/** 通过 Ref 写入动态百分比宽度，避免 JSX 静态内联样式。 */
function MeterBar({ label, value, tone }: { label: string; value: number; tone: 'success' | 'amber' | 'danger' }) {
  const clamped = Math.max(0, Math.min(100, Math.round(value)))
  const fillRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (fillRef.current) {
      fillRef.current.style.width = `${clamped}%`
    }
  }, [clamped])

  const barToneClass =
    tone === 'success' ? 'bg-emerald-400' : tone === 'danger' ? 'bg-red-400' : 'bg-[var(--naro-amber)]'

  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-center justify-between text-xs">
        <span className="text-[var(--naro-text-secondary)]">{label}</span>
        <span className="font-medium tabular-nums text-[var(--naro-text)]">{clamped} / 100</span>
      </div>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuenow={clamped}
        aria-valuemin={0}
        aria-valuemax={100}
        className="h-2 w-full overflow-hidden rounded-full bg-white/[0.08]"
      >
        <div ref={fillRef} className={cn('h-full rounded-full transition-all duration-300', barToneClass)} />
      </div>
    </div>
  )
}

/** 主角分栏：展示称呼、生命与体力视觉条、情绪状态、Buff 列表与自定义属性键值表。 */
export function ProtagonistTabView({ protagonist }: { protagonist?: ApiSchema<'ProtagonistState'> }) {
  if (!protagonist) {
    return (
      <EmptyState
        icon={<User className="h-5 w-5" aria-hidden="true" />}
        title="暂无主角状态记录"
        description="开启对话后将同步主角生命、体力、情绪与自定义扩展属性。"
        className="py-8"
      />
    )
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="rounded-xl border border-white/[0.08] bg-white/[0.02] p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="text-sm font-semibold text-[var(--naro-text)]">
              {protagonist.name?.trim() || '未命名主角'}
            </span>
            {protagonist.title ? <Badge tone="amber">{protagonist.title}</Badge> : null}
          </div>
          {protagonist.mood ? <Badge tone="neutral">情绪：{protagonist.mood}</Badge> : null}
        </div>
        {protagonist.status_summary ? (
          <p className="mt-2 mb-0 text-xs leading-relaxed text-[var(--naro-text-secondary)]">
            {protagonist.status_summary}
          </p>
        ) : null}
      </div>

      <div className="flex flex-col gap-3 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3">
        <MeterBar
          label="生命值"
          value={protagonist.health ?? 100}
          tone={(protagonist.health ?? 100) < 35 ? 'danger' : 'success'}
        />
        <MeterBar label="体力值" value={protagonist.energy ?? 100} tone="amber" />
      </div>

      {(protagonist.buffs ?? []).length > 0 ? (
        <div className="flex flex-col gap-2 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3">
          <span className="text-[11px] font-medium text-[var(--naro-text-muted)]">生效状态 / Buff</span>
          <div className="flex flex-wrap gap-1.5">
            {(protagonist.buffs ?? []).map((buff) => (
              <Badge key={buff} tone="amber">
                {buff}
              </Badge>
            ))}
          </div>
        </div>
      ) : null}

      {Object.keys(protagonist.attributes ?? {}).length > 0 ? (
        <div className="flex flex-col gap-2 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3">
          <span className="text-[11px] font-medium text-[var(--naro-text-muted)]">扩展属性</span>
          <div className="grid grid-cols-2 gap-2">
            {Object.entries(protagonist.attributes ?? {}).map(([attrKey, attrVal]) => (
              <div
                key={attrKey}
                className="flex items-center justify-between gap-2 rounded-lg border border-white/[0.06] bg-[#101015] px-2.5 py-1.5"
              >
                <span className="truncate text-xs text-[var(--naro-text-muted)]">{attrKey}</span>
                <span className="text-xs font-semibold tabular-nums text-[var(--naro-text)]">{String(attrVal)}</span>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  )
}

/** 关系分栏：展示 NPC 好感度、立场徽标、羁绊标签与备注。 */
export function RelationshipsTabView({ items }: { items: ApiSchema<'RelationshipItem'>[] }) {
  if (items.length === 0) {
    return (
      <EmptyState
        icon={<Users className="h-5 w-5" aria-hidden="true" />}
        title="尚未建立角色关系网"
        description="与场景中角色展开互动后，这里会持续追踪好感度、立场与羁绊变化。"
        className="py-8"
      />
    )
  }

  return (
    <div className="flex flex-col gap-2.5">
      {items.map((rel) => {
        const affinity = rel.affinity ?? 0
        const stanceMeta = resolveStanceMeta(rel.stance)
        return (
          <div
            key={rel.npc_id}
            className="flex flex-col gap-2 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3"
          >
            <div className="flex items-center justify-between gap-2">
              <div className="flex min-w-0 items-center gap-2">
                <span className="truncate text-sm font-semibold text-[var(--naro-text)]">{rel.name}</span>
                <Badge tone={stanceMeta.tone}>{stanceMeta.label}</Badge>
              </div>
              <span
                className={cn(
                  'text-xs font-semibold tabular-nums',
                  affinity > 0
                    ? 'text-[var(--naro-success)]'
                    : affinity < 0
                      ? 'text-[var(--naro-danger)]'
                      : 'text-[var(--naro-text-secondary)]',
                )}
              >
                好感 {affinity > 0 ? `+${affinity}` : affinity}
              </span>
            </div>
            {rel.bond_label ? (
              <div className="flex items-center gap-1.5">
                <Badge tone="outline">{rel.bond_label}</Badge>
              </div>
            ) : null}
            {rel.notes ? (
              <p className="m-0 text-xs leading-relaxed text-[var(--naro-text-secondary)]">{rel.notes}</p>
            ) : null}
          </div>
        )
      })}
    </div>
  )
}

/** 背包分栏：展示道具、装备与关键线索清单、数量与装备状态。 */
export function InventoryTabView({ items }: { items: ApiSchema<'InventoryItem'>[] }) {
  if (items.length === 0) {
    return (
      <EmptyState
        icon={<Backpack className="h-5 w-5" aria-hidden="true" />}
        title="行囊空空如也"
        description="当你在故事中拾取道具、装备或关键线索时，背包清单会自动记录。"
        className="py-8"
      />
    )
  }

  return (
    <div className="flex flex-col gap-2">
      {items.map((item) => {
        const categoryLabel = INVENTORY_CATEGORY_LABELS[item.category ?? 'item'] ?? item.category ?? '道具'
        return (
          <div
            key={item.item_id}
            className="flex flex-col gap-1.5 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3"
          >
            <div className="flex items-center justify-between gap-2">
              <div className="flex min-w-0 items-center gap-1.5">
                <span className="truncate text-sm font-medium text-[var(--naro-text)]">{item.name}</span>
                <Badge tone="neutral">{categoryLabel}</Badge>
                {item.equipped ? <Badge tone="amber">已装备</Badge> : null}
              </div>
              <span className="text-xs font-semibold tabular-nums text-[var(--naro-text-secondary)]">
                ×{item.quantity ?? 1}
              </span>
            </div>
            {item.description ? (
              <p className="m-0 text-xs leading-relaxed text-[var(--naro-text-muted)]">{item.description}</p>
            ) : null}
          </div>
        )
      })}
    </div>
  )
}

/** 任务分栏：展示任务状态分色徽标、目标进展与背景说明。 */
export function QuestsTabView({ items }: { items: ApiSchema<'QuestItem'>[] }) {
  if (items.length === 0) {
    return (
      <EmptyState
        icon={<Flag className="h-5 w-5" aria-hidden="true" />}
        title="暂无追踪中的剧情任务"
        description="承接委托、调查谜团或立下约定后，任务目标与推进进度将展示于此。"
        className="py-8"
      />
    )
  }

  return (
    <div className="flex flex-col gap-2.5">
      {items.map((quest) => {
        const statusMeta = QUEST_STATUS_META[quest.status ?? 'active']
        return (
          <div
            key={quest.quest_id}
            className="flex flex-col gap-1.5 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3"
          >
            <div className="flex items-start justify-between gap-2">
              <span className="text-sm font-semibold text-[var(--naro-text)]">{quest.title}</span>
              <Badge tone={statusMeta.tone}>{statusMeta.label}</Badge>
            </div>
            {quest.progress ? (
              <div className="rounded-lg border border-white/[0.06] bg-[#101015] px-2.5 py-1.5 text-xs text-[var(--naro-amber-bright)]">
                进度：{quest.progress}
              </div>
            ) : null}
            {quest.summary ? (
              <p className="m-0 text-xs leading-relaxed text-[var(--naro-text-secondary)]">{quest.summary}</p>
            ) : null}
          </div>
        )
      })}
    </div>
  )
}

/** 事件分栏：按回合时间线展示世界大事件与持续影响摘要。 */
export function EventsTabView({ items }: { items: ApiSchema<'WorldEventItem'>[] }) {
  if (items.length === 0) {
    return (
      <EmptyState
        icon={<Sparkles className="h-5 w-5" aria-hidden="true" />}
        title="尚未记录世界大事件"
        description="推动关键剧情节点或改变局势后，重要里程碑将按回合时间线归档。"
        className="py-8"
      />
    )
  }

  return (
    <ol className="m-0 flex list-none flex-col gap-3 border-l border-white/[0.1] pl-3.5">
      {items.map((ev) => (
        <li
          key={ev.event_id}
          className="relative flex flex-col gap-1 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3"
        >
          <span
            aria-hidden="true"
            className="absolute -left-[19px] top-4 h-2.5 w-2.5 rounded-full border-2 border-[#09090b] bg-[var(--naro-amber)]"
          />
          <div className="flex items-center justify-between gap-2">
            <span className="text-sm font-semibold text-[var(--naro-text)]">{ev.title}</span>
            <Badge tone="outline" className="tabular-nums">
              第 {ev.turn_number ?? 0} 回合
            </Badge>
          </div>
          {ev.summary ? (
            <p className="m-0 text-xs leading-relaxed text-[var(--naro-text-secondary)]">{ev.summary}</p>
          ) : null}
          {ev.impact ? <p className="m-0 text-[11px] text-[var(--naro-amber-bright)]">影响：{ev.impact}</p> : null}
        </li>
      ))}
    </ol>
  )
}
