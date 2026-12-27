import { Minus, Plus, RotateCcw, Search, UserSearch, X } from 'lucide-react'
import { type FormEvent, useEffect, useMemo, useState } from 'react'
import { AdaptiveSheet } from '@/components/primitives/AdaptiveSheet'
import { Button } from '@/components/primitives/Button'
import { Badge } from '@/components/primitives/Card'
import { FieldLabel, Input } from '@/components/primitives/Input'
import {
  cycleTagTriState,
  extractCustomSelectedTags,
  filterMarketTagGroups,
  getTagTriState,
  isValidUuid,
  TAG_TRI_STATE_META,
} from '@/features/market/marketConstants'
import { cn } from '@/utils/cn'

export interface TagFilterSelection {
  includeTags: string[]
  excludeTags: string[]
  creatorName: string
  characterId: string
}

export interface TagFilterSheetProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  includeTags: string[]
  excludeTags: string[]
  creatorName: string
  characterId: string
  onApply: (selection: TagFilterSelection) => void
}

/**
 * 角色广场高级筛选浮层（基于 AdaptiveSheet）：
 * 支持实时过滤五维分组标签、自定义标签加入必含/排除、三态循环点击以及按创作者昵称与角色卡 UUID 精确查找。
 */
export function TagFilterSheet({
  open,
  onOpenChange,
  includeTags,
  excludeTags,
  creatorName,
  characterId,
  onApply,
}: TagFilterSheetProps) {
  const [draftInclude, setDraftInclude] = useState<string[]>(includeTags)
  const [draftExclude, setDraftExclude] = useState<string[]>(excludeTags)
  const [draftCreatorName, setDraftCreatorName] = useState(creatorName)
  const [draftCharacterId, setDraftCharacterId] = useState(characterId)
  const [tagQuery, setTagQuery] = useState('')

  useEffect(() => {
    if (!open) return
    setDraftInclude(includeTags)
    setDraftExclude(excludeTags)
    setDraftCreatorName(creatorName)
    setDraftCharacterId(characterId)
    setTagQuery('')
  }, [open, includeTags, excludeTags, creatorName, characterId])

  const customTags = useMemo(
    () => extractCustomSelectedTags(draftInclude, draftExclude, tagQuery),
    [draftInclude, draftExclude, tagQuery],
  )
  const filteredGroups = useMemo(() => filterMarketTagGroups(tagQuery), [tagQuery])

  const trimmedCreator = draftCreatorName.trim()
  const trimmedUuid = draftCharacterId.trim()
  const isUuidInvalid = Boolean(trimmedUuid) && !isValidUuid(trimmedUuid)
  const totalSelected = draftInclude.length + draftExclude.length + (trimmedCreator ? 1 : 0) + (trimmedUuid ? 1 : 0)

  const handleCycleTag = (tag: string) => {
    const next = cycleTagTriState(getTagTriState(tag, draftInclude, draftExclude))
    setDraftInclude((prev) =>
      next === 'include' ? [...prev.filter((t) => t !== tag), tag] : prev.filter((t) => t !== tag),
    )
    setDraftExclude((prev) =>
      next === 'exclude' ? [...prev.filter((t) => t !== tag), tag] : prev.filter((t) => t !== tag),
    )
  }

  const handleAddCustomTag = (mode: 'include' | 'exclude') => {
    const normalized = tagQuery.trim().slice(0, 32)
    if (!normalized) return
    if (mode === 'include') {
      setDraftExclude((prev) => prev.filter((item) => item !== normalized))
      setDraftInclude((prev) => (prev.includes(normalized) ? prev : [...prev, normalized]))
    } else {
      setDraftInclude((prev) => prev.filter((item) => item !== normalized))
      setDraftExclude((prev) => (prev.includes(normalized) ? prev : [...prev, normalized]))
    }
    setTagQuery('')
  }

  const handleTagFormSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    handleAddCustomTag('include')
  }

  const handleReset = () => {
    setDraftInclude([])
    setDraftExclude([])
    setDraftCreatorName('')
    setDraftCharacterId('')
    setTagQuery('')
  }

  const handleApply = () => {
    if (isUuidInvalid) return
    onApply({
      includeTags: draftInclude,
      excludeTags: draftExclude,
      creatorName: trimmedCreator,
      characterId: trimmedUuid,
    })
    onOpenChange(false)
  }

  const renderTagButton = (tag: string) => {
    const state = getTagTriState(tag, draftInclude, draftExclude)
    const meta = TAG_TRI_STATE_META[state]
    return (
      <Button
        key={tag}
        variant="subtle"
        size="sm"
        data-tag-state={state}
        aria-label={`${tag}：${meta.label}`}
        aria-pressed={state !== 'ignore'}
        onClick={() => handleCycleTag(tag)}
        className={cn('h-8 rounded-full border px-3 text-xs font-medium', meta.className)}
      >
        {meta.prefix ? <span aria-hidden="true">{meta.prefix}</span> : null}
        <span>{tag}</span>
      </Button>
    )
  }

  return (
    <AdaptiveSheet
      open={open}
      onOpenChange={onOpenChange}
      title="高级标签与精确筛选"
      description="点击标签在「忽略 → + 必含 → - 排除」间循环切换，并可按创作者或角色卡 UUID 精准定位。"
      desktopVariant="drawer"
    >
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-white/[0.08] bg-white/[0.02] px-3 py-2 text-xs text-[var(--naro-text-secondary)]">
          <span className="inline-flex items-center gap-1.5">
            <Badge tone="amber">+ 必含</Badge>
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

        <form onSubmit={handleTagFormSubmit} className="flex flex-col gap-2">
          <FieldLabel htmlFor="market-tag-search" hint="支持实时过滤，回车默认加为必含">
            搜索或添加自定义标签
          </FieldLabel>
          <div className="flex flex-col gap-2 sm:flex-row">
            <div className="relative flex-1">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-[var(--naro-text-muted)]"
                aria-hidden="true"
              />
              <Input
                id="market-tag-search"
                value={tagQuery}
                maxLength={32}
                placeholder="搜索分组标签或输入自定义标签名..."
                onChange={(e) => setTagQuery(e.target.value)}
                className="pr-8 pl-9 text-xs"
              />
              {tagQuery ? (
                <Button
                  variant="subtle"
                  size="icon"
                  aria-label="清空标签搜索"
                  onClick={() => setTagQuery('')}
                  className="absolute top-1/2 right-1 h-7 w-7 -translate-y-1/2 rounded-lg"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </Button>
              ) : null}
            </div>
            <div className="flex shrink-0 items-center gap-1.5">
              <Button
                variant="amber"
                size="sm"
                disabled={!tagQuery.trim()}
                onClick={() => handleAddCustomTag('include')}
                className="h-10 flex-1 sm:flex-initial"
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                必含
              </Button>
              <Button
                variant="danger"
                size="sm"
                disabled={!tagQuery.trim()}
                onClick={() => handleAddCustomTag('exclude')}
                className="h-10 flex-1 sm:flex-initial"
              >
                <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                排除
              </Button>
            </div>
          </div>
        </form>

        <section aria-label="分组标签选择" className="flex flex-col gap-3.5">
          {customTags.length > 0 ? (
            <div className="flex flex-col gap-1.5">
              <span className="text-xs font-semibold text-[var(--naro-amber-bright)]">自定义已选</span>
              <div className="flex flex-wrap gap-1.5">{customTags.map(renderTagButton)}</div>
            </div>
          ) : null}

          {filteredGroups.length > 0 ? (
            filteredGroups.map((group) => (
              <div key={group.id} className="flex flex-col gap-1.5">
                <span className="text-xs font-semibold text-[var(--naro-text-secondary)]">{group.label}</span>
                <div className="flex flex-wrap gap-1.5">{group.tags.map(renderTagButton)}</div>
              </div>
            ))
          ) : (
            <p className="m-0 rounded-xl border border-dashed border-white/[0.1] bg-white/[0.02] px-3 py-4 text-center text-xs text-[var(--naro-text-muted)]">
              暂无匹配的预设标签，可直接点击上方「必含」或「排除」添加「{tagQuery.trim()}」
            </p>
          )}
        </section>

        <section
          aria-label="精确查找"
          className="flex flex-col gap-3 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3.5"
        >
          <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--naro-text)]">
            <UserSearch className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />
            <span>精确查找</span>
          </div>
          <div className="flex flex-col gap-1.5">
            <FieldLabel htmlFor="market-filter-creator">创作者昵称</FieldLabel>
            <Input
              id="market-filter-creator"
              value={draftCreatorName}
              maxLength={64}
              placeholder="输入创作者昵称，例如：林雾"
              onChange={(e) => setDraftCreatorName(e.target.value)}
              className="h-9 text-xs"
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <FieldLabel htmlFor="market-filter-character-id" hint="标准 36 位 UUID">
              角色卡 UUID
            </FieldLabel>
            <Input
              id="market-filter-character-id"
              value={draftCharacterId}
              hasError={isUuidInvalid}
              maxLength={64}
              placeholder="例如：11111111-1111-4111-8111-111111111111"
              onChange={(e) => setDraftCharacterId(e.target.value)}
              className="h-9 font-mono text-xs"
            />
            {isUuidInvalid ? (
              <p role="alert" className="m-0 text-[11px] text-[var(--naro-danger)]">
                请输入合法 UUID（格式如 xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx）
              </p>
            ) : (
              <p
                className={cn(
                  'm-0 text-[11px]',
                  trimmedUuid ? 'text-[var(--naro-success)]' : 'text-[var(--naro-text-muted)]',
                )}
              >
                {trimmedUuid ? 'UUID 格式有效，将精确匹配目标角色卡' : '留空则不按角色卡 UUID 过滤'}
              </p>
            )}
          </div>
        </section>

        <div className="flex items-center justify-between gap-2 border-t border-white/[0.08] pt-4">
          <Button variant="ghost" size="md" onClick={handleReset} disabled={totalSelected === 0}>
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            重置筛选
          </Button>
          <Button variant="primary" size="md" disabled={isUuidInvalid} onClick={handleApply}>
            {totalSelected > 0 ? `应用筛选 (${totalSelected})` : '应用筛选'}
          </Button>
        </div>
      </div>
    </AdaptiveSheet>
  )
}
