import { keepPreviousData, useQuery } from '@tanstack/react-query'
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Compass,
  Filter,
  HeartHandshake,
  RefreshCw,
  Search,
  Sparkles,
  X,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { EmptyState, Skeleton } from '@/components/primitives/Card'
import { Input } from '@/components/primitives/Input'
import { CharacterPosterCard } from '@/features/market/CharacterPosterCard'
import {
  DEFAULT_MARKET_FILTERS,
  MARKET_CATEGORIES,
  MARKET_FOCUS_SEARCH_EVENT,
  MARKET_PAGE_SIZE,
  MARKET_POSTER_GRID_CLASS,
  MARKET_SEARCH_DEBOUNCE_MS,
  MARKET_SKELETON_KEYS,
  MARKET_SORT_OPTIONS,
  type MarketFilterState,
} from '@/features/market/marketConstants'
import { type TagFilterSelection, TagFilterSheet } from '@/features/market/TagFilterSheet'
import { type CharacterListQuery, fetchCharacters } from '@/services/characterApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { useAuthStore } from '@/stores/authStore'
import { cn } from '@/utils/cn'

/**
 * 叙梦 Naro 角色广场主视图（`/`）。
 * 提供防抖关键词搜索（URL `?q=` 双向同步与 `/` 快捷键聚焦）、题材胶囊筛选、三态标签包含/排除筛选、
 * 多维排序、仅看关注切换与 3:4 电影感响应海报网格。
 */
export function MarketPage() {
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const searchInputRef = useRef<HTMLInputElement | null>(null)

  const user = useAuthStore((state) => state.user)
  const openAuthModal = useAuthStore((state) => state.openAuthModal)

  const urlQueryKeyword = searchParams.get('q') ?? ''
  const [searchInput, setSearchInput] = useState(urlQueryKeyword)
  const [debouncedKeyword, setDebouncedKeyword] = useState(urlQueryKeyword.trim())
  const [filters, setFilters] = useState<MarketFilterState>(DEFAULT_MARKET_FILTERS)
  const [tagSheetOpen, setTagSheetOpen] = useState(false)

  const { category, sort, onlyFollowing, includeTags, excludeTags, page } = filters

  const updateFilters = useCallback((patch: Partial<MarketFilterState>) => {
    setFilters((prev) => ({ ...prev, ...patch, page: patch.page ?? 1 }))
  }, [])

  const syncUrlKeyword = useCallback(
    (keyword: string) => {
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev)
          if (keyword) next.set('q', keyword)
          else next.delete('q')
          return next
        },
        { replace: true },
      )
    },
    [setSearchParams],
  )

  useEffect(() => {
    setSearchInput((prev) => (prev === urlQueryKeyword ? prev : urlQueryKeyword))
    setDebouncedKeyword((prev) => (prev === urlQueryKeyword.trim() ? prev : urlQueryKeyword.trim()))
  }, [urlQueryKeyword])

  useEffect(() => {
    const trimmed = searchInput.trim()
    if (trimmed === debouncedKeyword) return undefined
    const timer = window.setTimeout(() => {
      setDebouncedKeyword(trimmed)
      updateFilters({ page: 1 })
      syncUrlKeyword(trimmed)
    }, MARKET_SEARCH_DEBOUNCE_MS)
    return () => window.clearTimeout(timer)
  }, [searchInput, debouncedKeyword, syncUrlKeyword, updateFilters])

  useEffect(() => {
    const handleFocusSearch = () => {
      searchInputRef.current?.focus()
      searchInputRef.current?.select()
    }
    window.addEventListener(MARKET_FOCUS_SEARCH_EVENT, handleFocusSearch)
    return () => window.removeEventListener(MARKET_FOCUS_SEARCH_EVENT, handleFocusSearch)
  }, [])

  useEffect(() => {
    if (!user && onlyFollowing) updateFilters({ onlyFollowing: false })
  }, [user, onlyFollowing, updateFilters])

  const effectiveOnlyFollowing = Boolean(user && onlyFollowing)

  const queryParams: CharacterListQuery = useMemo(
    () => ({
      keyword: debouncedKeyword || undefined,
      category: category || undefined,
      include_tags: includeTags.length > 0 ? includeTags : undefined,
      exclude_tags: excludeTags.length > 0 ? excludeTags : undefined,
      sort,
      only_following: effectiveOnlyFollowing ? true : undefined,
      page,
      page_size: MARKET_PAGE_SIZE,
    }),
    [debouncedKeyword, category, includeTags, excludeTags, sort, effectiveOnlyFollowing, page],
  )

  const charactersQuery = useQuery({
    queryKey: queryKeys.characters(queryParams as Record<string, unknown>),
    queryFn: ({ signal }) => fetchCharacters(queryParams, signal),
    placeholderData: keepPreviousData,
  })

  const items = charactersQuery.data?.items ?? []
  const total = charactersQuery.data?.total ?? 0
  const hasMore = Boolean(charactersQuery.data?.has_more)
  const totalPages = Math.max(1, Math.ceil(total / MARKET_PAGE_SIZE))
  const activeTagCount = includeTags.length + excludeTags.length
  const hasActiveFilters = Boolean(debouncedKeyword || category || activeTagCount > 0 || effectiveOnlyFollowing)

  const handleToggleFollowing = () => {
    if (!user) {
      toast.info('请先登录后查看已关注创作者的角色')
      openAuthModal('login')
      return
    }
    updateFilters({ onlyFollowing: !onlyFollowing })
  }

  const handleApplyTags = (selection: TagFilterSelection) => {
    updateFilters({ includeTags: selection.includeTags, excludeTags: selection.excludeTags })
  }

  const handleClearSearch = () => {
    setSearchInput('')
    setDebouncedKeyword('')
    updateFilters({ page: 1 })
    syncUrlKeyword('')
    searchInputRef.current?.focus()
  }

  const handleResetAllFilters = () => {
    setSearchInput('')
    setDebouncedKeyword('')
    setFilters(DEFAULT_MARKET_FILTERS)
    syncUrlKeyword('')
  }

  const handleChangePage = (nextPage: number) => {
    updateFilters({ page: nextPage })
    window.scrollTo?.({ top: 0, behavior: 'smooth' })
  }

  return (
    <div className="mx-auto flex w-full max-w-[1600px] flex-col gap-5">
      <section className="flex flex-col gap-4 border-b border-white/[0.08] pb-5">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
          <div className="flex min-w-0 flex-col gap-1.5">
            <h1 className="m-0 text-xl font-semibold tracking-tight text-[var(--naro-text)] md:text-2xl">
              叙梦 Naro · 角色广场
            </h1>
            <p className="m-0 text-xs text-[var(--naro-text-muted)] md:text-sm">
              探索沉浸式 AI 角色卡、世界书与分支叙事剧场，按 `/` 随时直达检索。
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative min-w-0 flex-1 sm:min-w-64 lg:w-72 lg:flex-initial">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[var(--naro-text-muted)]"
                aria-hidden="true"
              />
              <Input
                ref={searchInputRef}
                type="search"
                aria-label="搜索角色名称或简介"
                placeholder="搜索角色、世界观或关键词..."
                value={searchInput}
                onChange={(event) => setSearchInput(event.target.value)}
                className="h-9 pr-9 pl-9 text-xs md:text-sm"
              />
              {searchInput ? (
                <Button
                  variant="subtle"
                  size="icon"
                  aria-label="清空搜索关键词"
                  onClick={handleClearSearch}
                  className="absolute top-1/2 right-1 h-7 w-7 -translate-y-1/2 rounded-lg"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </Button>
              ) : null}
            </div>

            <Button
              variant={activeTagCount > 0 ? 'amber' : 'ghost'}
              size="md"
              onClick={() => setTagSheetOpen(true)}
              className="h-9 shrink-0 px-3 text-xs md:text-sm"
            >
              <Filter className="h-3.5 w-3.5" aria-hidden="true" />
              <span>标签筛选</span>
              {activeTagCount > 0 ? (
                <span className="rounded-full bg-black/25 px-1.5 py-0.5 text-[11px] font-semibold tabular-nums">
                  +{includeTags.length}/-{excludeTags.length}
                </span>
              ) : null}
            </Button>

            <Button
              variant="primary"
              size="md"
              onClick={() => navigate('/studio')}
              className="h-9 shrink-0 px-3.5 text-xs md:text-sm"
            >
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              <span>创作角色</span>
            </Button>
          </div>
        </div>

        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div role="group" aria-label="题材分类筛选" className="flex flex-wrap items-center gap-1.5">
            {MARKET_CATEGORIES.map((item) => (
              <Button
                key={item.value || 'all'}
                variant="subtle"
                size="sm"
                aria-pressed={category === item.value}
                onClick={() => updateFilters({ category: item.value })}
                className={cn(
                  'h-8 rounded-full border px-3 text-xs',
                  category === item.value
                    ? 'border-amber-400/40 bg-[var(--naro-amber-soft)] font-semibold text-[var(--naro-amber-bright)]'
                    : 'border-white/[0.08] bg-white/[0.03] text-[var(--naro-text-secondary)] hover:border-white/[0.16]',
                )}
              >
                {item.label}
              </Button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div
              role="group"
              aria-label="排序方式"
              className="inline-flex items-center gap-1 rounded-xl border border-white/[0.08] bg-white/[0.03] p-1"
            >
              {MARKET_SORT_OPTIONS.map((option) => (
                <Button
                  key={option.value}
                  variant="subtle"
                  size="sm"
                  aria-pressed={sort === option.value}
                  onClick={() => updateFilters({ sort: option.value })}
                  className={cn(
                    'h-7 rounded-lg px-2.5 text-xs',
                    sort === option.value &&
                      'bg-[var(--naro-amber-soft)] font-semibold text-[var(--naro-amber-bright)]',
                  )}
                >
                  {option.label}
                </Button>
              ))}
            </div>

            <Button
              variant="ghost"
              size="sm"
              aria-pressed={effectiveOnlyFollowing}
              onClick={handleToggleFollowing}
              className={cn(
                'h-9 rounded-xl px-3 text-xs',
                effectiveOnlyFollowing &&
                  'border-amber-400/40 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
              )}
            >
              <HeartHandshake className="h-3.5 w-3.5" aria-hidden="true" />
              <span>仅看关注</span>
            </Button>
          </div>
        </div>

        {activeTagCount > 0 ? (
          <div className="flex flex-wrap items-center gap-1.5">
            {[
              ...includeTags.map((tag) => ({ tag, kind: 'include' as const })),
              ...excludeTags.map((tag) => ({ tag, kind: 'exclude' as const })),
            ].map(({ tag, kind }) => (
              <Button
                key={`${kind}-${tag}`}
                variant="subtle"
                size="sm"
                aria-label={`移除${kind === 'include' ? '包含' : '排除'}标签 ${tag}`}
                onClick={() =>
                  updateFilters(
                    kind === 'include'
                      ? { includeTags: includeTags.filter((item) => item !== tag) }
                      : { excludeTags: excludeTags.filter((item) => item !== tag) },
                  )
                }
                className={cn(
                  'h-7 rounded-full border px-2.5 text-[11px]',
                  kind === 'include'
                    ? 'border-amber-400/35 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]'
                    : 'border-red-400/35 bg-[var(--naro-danger-soft)] text-[var(--naro-danger)]',
                )}
              >
                <span>
                  {kind === 'include' ? '+' : '-'} {tag}
                </span>
                <X className="h-3 w-3" aria-hidden="true" />
              </Button>
            ))}
            <Button variant="subtle" size="sm" onClick={handleResetAllFilters} className="h-7 px-2 text-xs">
              清空全部筛选
            </Button>
          </div>
        ) : null}
      </section>

      {charactersQuery.isPending ? (
        <section aria-label="角色列表加载中" className={MARKET_POSTER_GRID_CLASS}>
          {MARKET_SKELETON_KEYS.map((key) => (
            <Skeleton key={key} className="aspect-[3/4] w-full rounded-2xl border border-white/[0.06]" />
          ))}
        </section>
      ) : charactersQuery.isError ? (
        <section
          role="alert"
          className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-red-400/25 bg-[var(--naro-danger-soft)] px-6 py-12 text-center"
        >
          <AlertTriangle className="h-7 w-7 text-[var(--naro-danger)]" aria-hidden="true" />
          <h2 className="m-0 text-sm font-semibold text-[var(--naro-text)]">加载角色广场失败</h2>
          <p className="m-0 max-w-md text-xs text-red-200/90">
            {extractErrorMessage(charactersQuery.error, '服务暂不可用，请检查网络连接后重试')}
          </p>
          <Button
            variant="primary"
            size="sm"
            loading={charactersQuery.isFetching}
            onClick={() => void charactersQuery.refetch()}
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            重试
          </Button>
        </section>
      ) : items.length === 0 ? (
        <EmptyState
          icon={<Compass className="h-5 w-5" aria-hidden="true" />}
          title={hasActiveFilters ? '未找到符合筛选条件的角色' : '角色广场暂未上架作品'}
          description={
            hasActiveFilters
              ? '尝试调整关键词、切换题材分类或放宽标签包含与排除规则。'
              : '成为第一位在叙梦 Naro 发布沉浸式角色卡的创作者。'
          }
          action={
            <>
              {hasActiveFilters ? (
                <Button variant="ghost" size="sm" onClick={handleResetAllFilters}>
                  清除筛选
                </Button>
              ) : null}
              <Button variant="primary" size="sm" onClick={() => navigate('/studio')}>
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                创作角色
              </Button>
            </>
          }
        />
      ) : (
        <>
          <section
            aria-label="角色海报广场"
            className={cn(
              MARKET_POSTER_GRID_CLASS,
              'transition-opacity duration-150',
              charactersQuery.isFetching && 'opacity-75',
            )}
          >
            {items.map((item) => (
              <CharacterPosterCard key={item.id} item={item} />
            ))}
          </section>

          <nav
            aria-label="角色广场分页导航"
            className="flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.08] pt-4 text-xs text-[var(--naro-text-muted)]"
          >
            <span className="tabular-nums">
              共 <strong className="font-semibold text-[var(--naro-text)]">{total}</strong> 位角色 · 第 {page} /{' '}
              {totalPages} 页
            </span>
            <div className="flex items-center gap-2">
              <Button
                variant="ghost"
                size="sm"
                disabled={page <= 1 || charactersQuery.isFetching}
                onClick={() => handleChangePage(Math.max(1, page - 1))}
              >
                <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                上一页
              </Button>
              <Button
                variant="ghost"
                size="sm"
                disabled={!hasMore || charactersQuery.isFetching}
                onClick={() => handleChangePage(page + 1)}
              >
                下一页
                <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Button>
            </div>
          </nav>
        </>
      )}

      <TagFilterSheet
        open={tagSheetOpen}
        onOpenChange={setTagSheetOpen}
        includeTags={includeTags}
        excludeTags={excludeTags}
        onApply={handleApplyTags}
      />
    </div>
  )
}
