import { Search } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Button } from '@/components/primitives/Button'
import { EmptyState } from '@/components/primitives/Card'
import { Input, Select } from '@/components/primitives/Input'
import {
  CONTROL_VARIABLE_GROUPS,
  CONTROL_VARIABLES_META,
  type ControlVariableGroupKey,
  type ControlVariableMeta,
  type ControlVariableValue,
} from '@/features/chat-workbench/inspector/controlVariablesMeta'
import { cn } from '@/utils/cn'

type VariableGroupFilter = 'all' | ControlVariableGroupKey

function VariableFieldRow({
  meta,
  value,
  onChange,
}: {
  meta: ControlVariableMeta
  value: ControlVariableValue
  onChange: (key: string, nextValue: ControlVariableValue) => void
}) {
  const inputId = `cp-var-${meta.key}`

  if (meta.inputType === 'boolean') {
    const enabled = Boolean(value)
    return (
      <div className="flex items-center justify-between gap-3 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3">
        <div className="flex min-w-0 flex-col gap-0.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-xs font-medium text-[var(--naro-text)]">{meta.label}</span>
            <code className="text-[10px] text-[var(--naro-text-muted)]">{meta.key}</code>
          </div>
          <p className="m-0 text-[11px] leading-relaxed text-[var(--naro-text-muted)]">{meta.description}</p>
        </div>
        <Button
          role="switch"
          aria-checked={enabled}
          aria-label={meta.label}
          variant={enabled ? 'amber' : 'ghost'}
          size="sm"
          onClick={() => onChange(meta.key, !enabled)}
          className="h-7 shrink-0 px-2.5 text-xs"
        >
          {enabled ? '已开启' : '已关闭'}
        </Button>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-1.5 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3">
      <div className="flex items-baseline justify-between gap-2">
        <label htmlFor={inputId} className="text-xs font-medium text-[var(--naro-text)]">
          {meta.label}
        </label>
        <code className="text-[10px] text-[var(--naro-text-muted)]">{meta.key}</code>
      </div>
      <p className="m-0 text-[11px] leading-relaxed text-[var(--naro-text-muted)]">{meta.description}</p>

      {meta.inputType === 'select' ? (
        <Select
          id={inputId}
          value={String(value)}
          onChange={(e) => onChange(meta.key, e.target.value)}
          className="h-9 text-xs"
        >
          {(meta.options ?? []).map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
          {meta.options && !meta.options.some((opt) => opt.value === String(value)) ? (
            <option value={String(value)}>{String(value)}</option>
          ) : null}
        </Select>
      ) : meta.inputType === 'number' ? (
        <div className="flex items-center gap-2">
          <Input
            id={inputId}
            type="number"
            min={meta.min}
            max={meta.max}
            step={meta.step ?? 1}
            value={typeof value === 'number' ? value : Number(meta.defaultValue)}
            onChange={(e) => {
              const parsed = Number(e.target.value)
              onChange(meta.key, Number.isFinite(parsed) ? parsed : Number(meta.defaultValue))
            }}
            className="h-9 text-xs tabular-nums"
          />
          {meta.unit ? <span className="shrink-0 text-xs text-[var(--naro-text-muted)]">{meta.unit}</span> : null}
        </div>
      ) : (
        <Input
          id={inputId}
          type="text"
          value={String(value)}
          placeholder={meta.placeholder}
          onChange={(e) => onChange(meta.key, e.target.value)}
          className="h-9 text-xs"
        />
      )}
    </div>
  )
}

export interface ControlVariablesSectionProps {
  variables: Record<string, ControlVariableValue>
  onChangeVariable: (key: string, nextValue: ControlVariableValue) => void
}

/**
 * 38 项主控变量分组筛选、关键词搜索与按类型自动渲染子面板。
 */
export function ControlVariablesSection({ variables, onChangeVariable }: ControlVariablesSectionProps) {
  const [groupFilter, setGroupFilter] = useState<VariableGroupFilter>('all')
  const [searchKeyword, setSearchKeyword] = useState('')

  const filteredVariables = useMemo(() => {
    const keyword = searchKeyword.trim().toLowerCase()
    return CONTROL_VARIABLES_META.filter((item) => {
      if (groupFilter !== 'all' && item.group !== groupFilter) return false
      if (!keyword) return true
      return (
        item.label.toLowerCase().includes(keyword) ||
        item.key.toLowerCase().includes(keyword) ||
        item.description.toLowerCase().includes(keyword)
      )
    })
  }, [groupFilter, searchKeyword])

  return (
    <div className="flex flex-col gap-3">
      <div className="relative">
        <Search
          className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--naro-text-muted)]"
          aria-hidden="true"
        />
        <Input
          aria-label="搜索主控变量"
          value={searchKeyword}
          onChange={(e) => setSearchKeyword(e.target.value)}
          placeholder="搜索变量名称、说明或英文键名..."
          className="h-9 pl-8 text-xs"
        />
      </div>

      <div role="group" aria-label="主控变量分组筛选" className="flex flex-wrap gap-1.5">
        <Button
          variant="ghost"
          size="sm"
          aria-pressed={groupFilter === 'all'}
          onClick={() => setGroupFilter('all')}
          className={cn(
            'h-7 px-2.5 text-xs',
            groupFilter === 'all' && 'border-amber-400/45 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
          )}
        >
          全部 ({CONTROL_VARIABLES_META.length})
        </Button>
        {CONTROL_VARIABLE_GROUPS.map((group) => {
          const active = groupFilter === group.key
          return (
            <Button
              key={group.key}
              variant="ghost"
              size="sm"
              aria-pressed={active}
              onClick={() => setGroupFilter(group.key)}
              className={cn(
                'h-7 px-2.5 text-xs',
                active && 'border-amber-400/45 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
              )}
            >
              {group.label}
            </Button>
          )
        })}
      </div>

      {filteredVariables.length > 0 ? (
        <div className="flex flex-col gap-2">
          {filteredVariables.map((meta) => (
            <VariableFieldRow
              key={meta.key}
              meta={meta}
              value={variables[meta.key] ?? meta.defaultValue}
              onChange={onChangeVariable}
            />
          ))}
        </div>
      ) : (
        <EmptyState
          icon={<Search className="h-5 w-5" aria-hidden="true" />}
          title="未找到匹配的主控变量"
          description="请调整搜索关键词或切换回「全部」分组查看全部 38 项参数。"
          className="py-8"
        />
      )}
    </div>
  )
}
