import { Minus, Plus, RotateCcw } from 'lucide-react'
import { type FormEvent, useEffect, useMemo, useState } from 'react'
import { AdaptiveSheet } from '@/components/primitives/AdaptiveSheet'
import { Button } from '@/components/primitives/Button'
import { Badge } from '@/components/primitives/Card'
import { FieldLabel, Input } from '@/components/primitives/Input'
import { cycleTagTriState, MARKET_PRESET_TAGS, type TagTriState } from '@/features/market/marketConstants'
import { cn } from '@/utils/cn'

export interface TagFilterSelection {
  includeTags: string[]
  excludeTags: string[]
}

export interface TagFilterSheetProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  includeTags: string[]
  excludeTags: string[]
  onApply: (selection: TagFilterSelection) => void
}

function getTagState(tag: string, includeList: ReadonlyArray<string>, excludeList: ReadonlyArray<string>): TagTriState {
  if (includeList.includes(tag)) return 'include'
  if (excludeList.includes(tag)) return 'exclude'
  return 'ignore'
}

function getStateAccessibleLabel(state: TagTriState): string {
  if (state === 'include') return '已包含'
  if (state === 'exclude') return '已排除'
  return '忽略'
}

/**
 * 三态标签筛选浮层（基于 AdaptiveSheet）：
 * 每个标签支持循环点击切换「忽略 → 包含（暖金 +）→ 排除（暗红 -）」，并支持输入自定义标签加入包含或排除列表。
 */
export function TagFilterSheet({ open, onOpenChange, includeTags, excludeTags, onApply }: TagFilterSheetProps) {
  const [draftInclude, setDraftInclude] = useState<string[]>(includeTags)
  const [draftExclude, setDraftExclude] = useState<string[]>(excludeTags)
  const [customInput, setCustomInput] = useState('')

  useEffect(() => {
    if (open) {
      setDraftInclude(includeTags)
      setDraftExclude(excludeTags)
      setCustomInput('')
    }
  }, [open, includeTags, excludeTags])

  const allDisplayTags = useMemo(() => {
    const merged: string[] = [...MARKET_PRESET_TAGS]
    const seen = new Set(merged)
    for (const tag of [...draftInclude, ...draftExclude]) {
      if (!seen.has(tag)) {
        seen.add(tag)
        merged.push(tag)
      }
    }
    return merged
  }, [draftInclude, draftExclude])

  const handleCycleTag = (tag: string) => {
    const current = getTagState(tag, draftInclude, draftExclude)
    const next = cycleTagTriState(current)

    setDraftInclude((prev) => {
      const without = prev.filter((item) => item !== tag)
      return next === 'include' ? [...without, tag] : without
    })
    setDraftExclude((prev) => {
      const without = prev.filter((item) => item !== tag)
      return next === 'exclude' ? [...without, tag] : without
    })
  }

  const handleAddCustomTag = (mode: 'include' | 'exclude') => {
    const normalized = customInput.trim().slice(0, 32)
    if (!normalized) return

    if (mode === 'include') {
      setDraftExclude((prev) => prev.filter((item) => item !== normalized))
      setDraftInclude((prev) => (prev.includes(normalized) ? prev : [...prev, normalized]))
    } else {
      setDraftInclude((prev) => prev.filter((item) => item !== normalized))
      setDraftExclude((prev) => (prev.includes(normalized) ? prev : [...prev, normalized]))
    }
    setCustomInput('')
  }

  const handleCustomFormSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    handleAddCustomTag('include')
  }

  const handleReset = () => {
    setDraftInclude([])
    setDraftExclude([])
    setCustomInput('')
  }

  const handleApply = () => {
    onApply({ includeTags: draftInclude, excludeTags: draftExclude })
    onOpenChange(false)
  }

  const totalSelected = draftInclude.length + draftExclude.length

  return (
    <AdaptiveSheet
      open={open}
      onOpenChange={onOpenChange}
      title="三态标签筛选"
      description="循环点击标签可在「忽略 → 包含 (+) → 排除 (-)」之间切换，精准控制广场呈现。"
      desktopVariant="drawer"
    >
      <div className="flex flex-col gap-5">
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-white/[0.08] bg-white/[0.02] px-3 py-2.5 text-xs text-[var(--naro-text-secondary)]">
          <span className="inline-flex items-center gap-1.5">
            <Badge tone="amber">+ 包含</Badge>
            <span>必须匹配</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <Badge tone="danger">- 排除</Badge>
            <span>隐藏相关角色</span>
          </span>
          <span className="ml-auto tabular-nums text-[var(--naro-text-muted)]">
            已选 +{draftInclude.length} / -{draftExclude.length}
          </span>
        </div>

        <form onSubmit={handleCustomFormSubmit} className="flex flex-col gap-2">
          <FieldLabel htmlFor="market-custom-tag" hint="回车默认加入包含">
            添加自定义标签
          </FieldLabel>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Input
              id="market-custom-tag"
              value={customInput}
              maxLength={32}
              placeholder="输入任意标签名，例如：时间循环"
              onChange={(event) => setCustomInput(event.target.value)}
              className="flex-1"
            />
            <div className="flex shrink-0 items-center gap-1.5">
              <Button
                variant="amber"
                size="sm"
                disabled={!customInput.trim()}
                onClick={() => handleAddCustomTag('include')}
                className="h-10 flex-1 sm:flex-initial"
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                包含
              </Button>
              <Button
                variant="danger"
                size="sm"
                disabled={!customInput.trim()}
                onClick={() => handleAddCustomTag('exclude')}
                className="h-10 flex-1 sm:flex-initial"
              >
                <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                排除
              </Button>
            </div>
          </div>
        </form>

        <section aria-label="推荐与已选标签列表" className="flex flex-col gap-2.5">
          <span className="text-xs font-medium tracking-wide text-[var(--naro-text-secondary)]">
            热门标签（点击循环切换三态）
          </span>
          <div className="flex flex-wrap gap-2">
            {allDisplayTags.map((tag) => {
              const state = getTagState(tag, draftInclude, draftExclude)
              return (
                <Button
                  key={tag}
                  variant="subtle"
                  size="sm"
                  data-tag-state={state}
                  aria-label={`${tag}：${getStateAccessibleLabel(state)}`}
                  aria-pressed={state !== 'ignore'}
                  onClick={() => handleCycleTag(tag)}
                  className={cn(
                    'h-8 rounded-full border px-3 text-xs font-medium',
                    state === 'ignore' &&
                      'border-white/[0.1] bg-white/[0.03] text-[var(--naro-text-secondary)] hover:border-white/[0.2] hover:bg-white/[0.07]',
                    state === 'include' &&
                      'border-amber-400/45 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)] hover:bg-amber-500/20',
                    state === 'exclude' &&
                      'border-red-400/45 bg-[var(--naro-danger-soft)] text-[var(--naro-danger)] hover:bg-red-500/20',
                  )}
                >
                  {state === 'include' ? <span aria-hidden="true">+</span> : null}
                  {state === 'exclude' ? <span aria-hidden="true">-</span> : null}
                  <span>{tag}</span>
                </Button>
              )
            })}
          </div>
        </section>

        <div className="flex items-center justify-between gap-2 border-t border-white/[0.08] pt-4">
          <Button variant="ghost" size="md" onClick={handleReset} disabled={totalSelected === 0}>
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            重置筛选
          </Button>
          <Button variant="primary" size="md" onClick={handleApply}>
            {totalSelected > 0 ? `应用筛选 (${totalSelected})` : '应用筛选'}
          </Button>
        </div>
      </div>
    </AdaptiveSheet>
  )
}
