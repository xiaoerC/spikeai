import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, ArrowRight, Flame, Hash, RefreshCw, Search, X } from 'lucide-react'
import { type FormEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { AdaptiveSheet } from '@/components/primitives/AdaptiveSheet'
import { Button } from '@/components/primitives/Button'
import { Badge, Skeleton } from '@/components/primitives/Card'
import { Input } from '@/components/primitives/Input'
import { fetchCharacterMarketSummary, fetchCharacters } from '@/services/characterApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'
import { formatCompactNumber } from '@/utils/sanitize'

const SEARCH_DEBOUNCE_MS = 250
const SEARCH_RESULT_LIMIT = 6
const CARD_SKELETON_KEYS = ['sk-c1', 'sk-c2', 'sk-c3', 'sk-c4'] as const
const TAG_SKELETON_KEYS = ['sk-t1', 'sk-t2', 'sk-t3', 'sk-t4', 'sk-t5', 'sk-t6'] as const
const KBD_CLS = 'rounded border border-white/[0.14] bg-white/[0.05] px-1.5 py-0.5 font-mono text-[10px]'

export interface SearchCommandModalProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

function QueryErrorRow({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-red-400/25 bg-[var(--naro-danger-soft)] px-3 py-2 text-xs text-red-200"
    >
      <span className="inline-flex items-center gap-1.5">
        <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-[var(--naro-danger)]" aria-hidden="true" />
        <span>{message}</span>
      </span>
      <Button variant="ghost" size="sm" onClick={onRetry} className="h-7 px-2.5">
        <RefreshCw className="h-3 w-3" aria-hidden="true" />
        重试
      </Button>
    </div>
  )
}

function SearchCharacterCard({ item, onSelect }: { item: ApiSchema<'CharacterListItem'>; onSelect: () => void }) {
  const [imageFailed, setImageFailed] = useState(false)
  const coverUrl = item.avatar_url?.trim() || ''
  const monogram = (item.name.trim().slice(0, 1) || '梦').toUpperCase()
  const hotScore = Number(item.metrics?.hot_score ?? 0)

  return (
    <Link
      to={`/characters/${item.id}`}
      onClick={onSelect}
      className={cn(
        'group flex min-w-0 items-center gap-3 rounded-xl border border-white/[0.08] bg-white/[0.03] p-2.5',
        'transition-colors hover:border-amber-400/35 hover:bg-white/[0.06]',
        'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400/60',
      )}
    >
      <div className="h-14 w-11 shrink-0 overflow-hidden rounded-lg border border-white/[0.1] bg-[var(--naro-surface)]">
        {coverUrl && !imageFailed ? (
          <img
            src={coverUrl}
            alt={`${item.name} 封面`}
            loading="lazy"
            decoding="async"
            onError={() => setImageFailed(true)}
            className="h-full w-full object-cover transition-transform duration-200 group-hover:scale-105"
          />
        ) : (
          <div
            aria-hidden="true"
            className="flex h-full w-full items-center justify-center bg-gradient-to-br from-[#231b12] via-[#141319] to-[#0a0a0d] font-serif text-lg font-semibold text-amber-200/40"
          >
            {monogram}
          </div>
        )}
      </div>

      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex items-center gap-1.5">
          <span className="truncate text-sm font-medium text-[var(--naro-text)] group-hover:text-[var(--naro-amber-bright)]">
            {item.name}
          </span>
          {item.is_nsfw ? (
            <Badge tone="danger" className="shrink-0 px-1.5 py-0 text-[10px]">
              绅士
            </Badge>
          ) : null}
        </div>
        {item.tagline ? <p className="m-0 line-clamp-1 text-xs text-[var(--naro-text-muted)]">{item.tagline}</p> : null}
        <div className="flex items-center justify-between gap-2 text-[11px] text-[var(--naro-text-muted)]">
          <span className="min-w-0 truncate">@{item.creator_name}</span>
          <span className="inline-flex shrink-0 items-center gap-1 font-medium tabular-nums text-[var(--naro-amber-bright)]">
            <Flame className="h-3 w-3" aria-hidden="true" />
            {formatCompactNumber(hotScore)}
          </span>
        </div>
      </div>
    </Link>
  )
}

function CharacterGridBody(props: {
  loading: boolean
  errorMessage: string | null
  onRetry: () => void
  items: ReadonlyArray<ApiSchema<'CharacterListItem'>>
  onSelect: () => void
  emptyNode: ReactNode
}) {
  if (props.loading) {
    return (
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
        {CARD_SKELETON_KEYS.map((key) => (
          <Skeleton key={key} className="h-20 w-full rounded-xl" />
        ))}
      </div>
    )
  }
  if (props.errorMessage) return <QueryErrorRow message={props.errorMessage} onRetry={props.onRetry} />
  if (props.items.length === 0) return <>{props.emptyNode}</>
  return (
    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
      {props.items.map((item) => (
        <SearchCharacterCard key={item.id} item={item} onSelect={props.onSelect} />
      ))}
    </div>
  )
}

/**
 * 全局角色与标签命令搜索弹窗（基于 AdaptiveSheet）：
 * 自动聚焦输入框并执行 250ms 防抖实时检索（Enter 携带 `?q=` 跳转广场），空输入态展示「热门标签」与「大家都在看」。
 */
export function SearchCommandModal({ open, onOpenChange }: SearchCommandModalProps) {
  const navigate = useNavigate()
  const inputRef = useRef<HTMLInputElement | null>(null)
  const [keyword, setKeyword] = useState('')
  const [debouncedKeyword, setDebouncedKeyword] = useState('')

  useEffect(() => {
    if (!open) {
      setKeyword('')
      setDebouncedKeyword('')
      return undefined
    }
    const timer = window.setTimeout(() => {
      setKeyword('')
      setDebouncedKeyword('')
      inputRef.current?.focus()
    }, 30)
    return () => window.clearTimeout(timer)
  }, [open])

  useEffect(() => {
    if (!open) return undefined
    const trimmed = keyword.trim()
    if (!trimmed) {
      setDebouncedKeyword('')
      return undefined
    }
    const timer = window.setTimeout(() => setDebouncedKeyword(trimmed), SEARCH_DEBOUNCE_MS)
    return () => window.clearTimeout(timer)
  }, [keyword, open])

  const trimmedInput = keyword.trim()
  const isDebouncing = trimmedInput.length > 0 && trimmedInput !== debouncedKeyword
  const searchParams = { keyword: debouncedKeyword, page: 1, page_size: SEARCH_RESULT_LIMIT } as const
  const hotParams = { sort: 'hot' as const, page: 1, page_size: SEARCH_RESULT_LIMIT }

  const searchQuery = useQuery({
    queryKey: queryKeys.characters(searchParams),
    queryFn: ({ signal }) => fetchCharacters(searchParams, signal),
    enabled: open && debouncedKeyword.length > 0,
  })
  const hotCharactersQuery = useQuery({
    queryKey: queryKeys.characters(hotParams),
    queryFn: ({ signal }) => fetchCharacters(hotParams, signal),
    enabled: open,
  })
  const summaryQuery = useQuery({
    queryKey: queryKeys.characterMarketSummary(),
    queryFn: ({ signal }) => fetchCharacterMarketSummary(signal),
    enabled: open,
  })

  const closeModal = () => onOpenChange(false)
  const navigateToMarketSearch = (rawQuery: string) => {
    const normalized = rawQuery.trim()
    onOpenChange(false)
    navigate(normalized ? `/?q=${encodeURIComponent(normalized)}` : '/')
  }
  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    navigateToMarketSearch(keyword)
  }
  const handleSelectTag = (tag: string) => {
    onOpenChange(false)
    navigate(`/?tag=${encodeURIComponent(tag)}`)
  }

  const hotTags = summaryQuery.data?.hot_tags ?? []

  return (
    <AdaptiveSheet
      open={open}
      onOpenChange={onOpenChange}
      desktopVariant="modal"
      title="全局搜索角色与标签"
      className="max-h-[85dvh] max-w-2xl"
    >
      <div className="flex flex-col gap-5">
        <form onSubmit={handleSubmit} className="relative flex items-center">
          <Search
            className="pointer-events-none absolute left-3.5 h-4 w-4 text-[var(--naro-amber-bright)]"
            aria-hidden="true"
          />
          <Input
            ref={inputRef}
            autoFocus
            type="search"
            aria-label="全局搜索角色或标签"
            placeholder="搜索角色名称、世界观或创作者，回车前往角色广场..."
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
            className="h-11 pr-10 pl-10 text-sm"
          />
          {keyword ? (
            <Button
              variant="subtle"
              size="icon"
              aria-label="清空搜索词"
              onClick={() => {
                setKeyword('')
                setDebouncedKeyword('')
                inputRef.current?.focus()
              }}
              className="absolute right-1.5 h-8 w-8 rounded-lg"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </Button>
          ) : null}
        </form>

        {trimmedInput.length > 0 ? (
          <section aria-label="实时搜索结果" className="flex flex-col gap-3">
            <div className="flex items-center justify-between gap-2">
              <h3 className="m-0 text-xs font-semibold tracking-wide text-[var(--naro-text-secondary)]">
                实时匹配角色
              </h3>
              <Button
                variant="subtle"
                size="sm"
                onClick={() => navigateToMarketSearch(trimmedInput)}
                className="h-7 px-2 text-xs text-[var(--naro-amber-bright)]"
              >
                <span>在广场查看全部</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Button>
            </div>
            <CharacterGridBody
              loading={isDebouncing || searchQuery.isPending}
              errorMessage={
                searchQuery.isError ? extractErrorMessage(searchQuery.error, '实时检索失败，请稍后重试') : null
              }
              onRetry={() => void searchQuery.refetch()}
              items={searchQuery.data?.items ?? []}
              onSelect={closeModal}
              emptyNode={
                <div className="flex flex-col items-center gap-2.5 rounded-xl border border-dashed border-white/[0.1] bg-white/[0.02] px-4 py-7 text-center">
                  <p className="m-0 text-xs text-[var(--naro-text-muted)]">
                    未在快捷结果中找到「{debouncedKeyword}」相关角色
                  </p>
                  <Button variant="ghost" size="sm" onClick={() => navigateToMarketSearch(debouncedKeyword)}>
                    携带关键词前往角色广场
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Button>
                </div>
              }
            />
          </section>
        ) : (
          <div className="flex flex-col gap-5">
            <section aria-label="热门标签" className="flex flex-col gap-2.5">
              <div className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-[var(--naro-text-secondary)]">
                <Hash className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                <span>热门标签</span>
              </div>
              {summaryQuery.isPending ? (
                <div className="flex flex-wrap gap-2">
                  {TAG_SKELETON_KEYS.map((key) => (
                    <Skeleton key={key} className="h-7 w-20 rounded-full" />
                  ))}
                </div>
              ) : summaryQuery.isError ? (
                <QueryErrorRow
                  message={extractErrorMessage(summaryQuery.error, '加载热门标签失败')}
                  onRetry={() => void summaryQuery.refetch()}
                />
              ) : hotTags.length === 0 ? (
                <p className="m-0 text-xs text-[var(--naro-text-muted)]">暂无热门标签数据</p>
              ) : (
                <div className="flex flex-wrap gap-2">
                  {hotTags.map((tagItem) => (
                    <Button
                      key={tagItem.tag}
                      variant="subtle"
                      size="sm"
                      onClick={() => handleSelectTag(tagItem.tag)}
                      className="h-8 rounded-full border border-white/[0.1] bg-white/[0.03] px-3 text-xs text-[var(--naro-text-secondary)] hover:border-amber-400/35 hover:bg-[var(--naro-amber-soft)] hover:text-[var(--naro-amber-bright)]"
                    >
                      <span>#{tagItem.tag}</span>
                      <span className="text-[11px] tabular-nums text-[var(--naro-text-muted)]">
                        {formatCompactNumber(tagItem.count)}
                      </span>
                    </Button>
                  ))}
                </div>
              )}
            </section>

            <section aria-label="大家都在看" className="flex flex-col gap-2.5">
              <div className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-[var(--naro-text-secondary)]">
                <Flame className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                <span>大家都在看</span>
              </div>
              <CharacterGridBody
                loading={hotCharactersQuery.isPending}
                errorMessage={
                  hotCharactersQuery.isError ? extractErrorMessage(hotCharactersQuery.error, '加载热门推荐失败') : null
                }
                onRetry={() => void hotCharactersQuery.refetch()}
                items={hotCharactersQuery.data?.items ?? []}
                onSelect={closeModal}
                emptyNode={<p className="m-0 text-xs text-[var(--naro-text-muted)]">暂无热门推荐角色</p>}
              />
            </section>
          </div>
        )}

        <footer className="border-t border-white/[0.08] pt-3 text-xs text-[var(--naro-text-muted)]">
          搜索覆盖全部分区，按 <kbd className={KBD_CLS}>/</kbd> 随时唤起，按 <kbd className={KBD_CLS}>Esc</kbd> 关闭
        </footer>
      </div>
    </AdaptiveSheet>
  )
}
