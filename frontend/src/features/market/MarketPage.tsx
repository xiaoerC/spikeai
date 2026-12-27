import { keepPreviousData, useInfiniteQuery, useQuery } from '@tanstack/react-query'
import {
  AlertTriangle,
  Compass,
  Heart,
  HeartHandshake,
  RefreshCw,
  Search,
  SlidersHorizontal,
  Sparkles,
  X,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { EmptyState, Skeleton } from '@/components/primitives/Card'
import { Input } from '@/components/primitives/Input'
import { CharacterPosterCard } from '@/features/market/CharacterPosterCard'
import { MarketZoneStrip } from '@/features/market/MarketZoneStrip'
import * as M from '@/features/market/marketConstants'
import { type TagFilterSelection, TagFilterSheet } from '@/features/market/TagFilterSheet'
import { fetchCharacterMarketSummary, fetchCharacters } from '@/services/characterApi'
import { createChatSession } from '@/services/chatSessionApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { useAuthStore } from '@/stores/authStore'
import { useUiStore } from '@/stores/uiStore'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'

const P = M.MARKET_PILL_STYLES
const L = M.MARKET_LAYOUT_STYLES
const pillClass = (active: boolean, pad = 'px-2.5') =>
  cn('h-7 shrink-0 rounded-full border text-xs', pad, active ? P.active : P.idle)

/**
 * 叙梦 Naro 角色广场主视图（`/`）。
 * 集成顶部剧情/绅士分区条、双向同步 `?q=` 与 `?tag=` 的检索控制、单行高密度主筛选栏、
 * 三态分组标签与精确查找抽屉、3:4 电影感海报网格、一键发起对话及多页累积「加载更多」。
 */
export function MarketPage() {
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const searchInputRef = useRef<HTMLInputElement | null>(null)
  const user = useAuthStore((s) => s.user)
  const openAuthModal = useAuthStore((s) => s.openAuthModal)
  const contentZone = useUiStore((s) => s.preferences.contentZone)
  const setSearchCommandOpen = useUiStore((s) => s.setSearchCommandOpen)

  const urlKeyword = searchParams.get('q') ?? ''
  const urlTag = searchParams.get('tag')?.trim() ?? ''
  const urlCategory = searchParams.get('category')?.trim() ?? ''
  const [searchInput, setSearchInput] = useState(urlKeyword)
  const [debouncedKeyword, setDebouncedKeyword] = useState(urlKeyword.trim())
  const [filters, setFilters] = useState<M.MarketFilterState>(() => ({
    ...M.createInitialMarketFilters(useUiStore.getState().preferences.contentZone, urlTag),
    category: urlCategory,
  }))
  const [tagSheetOpen, setTagSheetOpen] = useState(false)
  const [quickChattingId, setQuickChattingId] = useState<string | null>(null)
  const lastUrlTagRef = useRef(urlTag)
  const lastUrlCategoryRef = useRef(urlCategory)
  const lastZoneRef = useRef(contentZone)

  const updateFilters = (patch: Partial<M.MarketFilterState>) => setFilters((prev) => ({ ...prev, ...patch }))
  const syncUrl = (patch: { q?: string | null; tag?: string | null }) =>
    setSearchParams((prev) => M.patchMarketSearchParams(prev, patch), { replace: true })
  const syncTagParam = (tags: string[]) => {
    const firstTag = tags[0] ?? null
    lastUrlTagRef.current = firstTag ?? ''
    syncUrl({ tag: firstTag })
  }

  useEffect(() => {
    setSearchInput((prev) => (prev === urlKeyword ? prev : urlKeyword))
    setDebouncedKeyword((prev) => (prev === urlKeyword.trim() ? prev : urlKeyword.trim()))
    if (urlTag !== lastUrlTagRef.current) {
      lastUrlTagRef.current = urlTag
      if (urlTag) setFilters((prev) => M.mergeUrlTagIntoFilters(prev, urlTag))
    }
    if (urlCategory !== lastUrlCategoryRef.current) {
      lastUrlCategoryRef.current = urlCategory
      setFilters((prev) => ({ ...prev, category: urlCategory }))
    }
  }, [urlKeyword, urlTag, urlCategory])

  useEffect(() => {
    if (contentZone === lastZoneRef.current) return
    lastZoneRef.current = contentZone
    setFilters((prev) => ({ ...prev, isNsfw: M.contentZoneToIsNsfw(contentZone) }))
  }, [contentZone])

  useEffect(() => {
    const trimmed = searchInput.trim()
    if (trimmed === debouncedKeyword) return undefined
    const timer = window.setTimeout(() => {
      setDebouncedKeyword(trimmed)
      setSearchParams((prev) => M.patchMarketSearchParams(prev, { q: trimmed || null }), { replace: true })
    }, M.MARKET_SEARCH_DEBOUNCE_MS)
    return () => window.clearTimeout(timer)
  }, [searchInput, debouncedKeyword, setSearchParams])

  useEffect(() => {
    const onFocus = () => {
      searchInputRef.current?.focus()
      searchInputRef.current?.select()
    }
    window.addEventListener(M.MARKET_FOCUS_SEARCH_EVENT, onFocus)
    return () => window.removeEventListener(M.MARKET_FOCUS_SEARCH_EVENT, onFocus)
  }, [])

  useEffect(() => {
    if (!user && (filters.onlyFollowing || filters.onlyFavorited)) {
      setFilters((prev) => ({ ...prev, onlyFollowing: false, onlyFavorited: false }))
    }
  }, [user, filters.onlyFollowing, filters.onlyFavorited])

  const isAuthed = Boolean(user)
  const summaryQuery = useQuery({
    queryKey: queryKeys.characterMarketSummary(),
    queryFn: ({ signal }) => fetchCharacterMarketSummary(signal),
    staleTime: 60_000,
  })
  const baseQuery = M.buildMarketBaseQuery(filters, debouncedKeyword, isAuthed)
  const charactersQuery = useInfiniteQuery({
    queryKey: queryKeys.characters(baseQuery as Record<string, unknown>),
    initialPageParam: 1,
    queryFn: ({ pageParam, signal }) => fetchCharacters({ ...baseQuery, page: pageParam }, signal),
    getNextPageParam: (lastPage, allPages) => (lastPage.has_more ? (lastPage.page ?? allPages.length) + 1 : undefined),
    placeholderData: keepPreviousData,
  })

  const items = M.dedupeCharactersById(charactersQuery.data?.pages ?? [])
  const total = charactersQuery.data?.pages[0]?.total ?? 0
  const activeChips = M.buildActiveFilterChips(filters)
  const quickHotTags = M.resolveQuickHotTags(summaryQuery.data)
  const activeAdvancedCount = M.countActiveAdvancedFilters(filters)
  const effectiveFollowing = isAuthed && filters.onlyFollowing
  const effectiveFavorited = isAuthed && filters.onlyFavorited
  const hasActiveFilters = M.hasActiveMarketFilters(filters, debouncedKeyword, isAuthed)

  const toggleAuthFilter = (field: 'onlyFollowing' | 'onlyFavorited') => {
    if (!user) {
      toast.info(M.MARKET_AUTH_FILTER_TIPS[field])
      openAuthModal('login')
      return
    }
    updateFilters({ [field]: !filters[field] })
  }
  const toggleIncludeTag = (tag: string) => {
    const next = M.toggleIncludeTagInFilters(filters, tag)
    setFilters(next)
    syncTagParam(next.includeTags)
  }
  const removeChip = (chip: M.MarketActiveFilterChip) => {
    const next = M.removeFilterChipFromState(filters, chip)
    setFilters(next)
    if (chip.kind === 'include') syncTagParam(next.includeTags)
  }
  const handleSortClick = (value: M.MarketSortValue) =>
    value === 'random' && filters.sort === 'random' ? void charactersQuery.refetch() : updateFilters({ sort: value })
  const handleClearSearch = () => {
    setSearchInput('')
    setDebouncedKeyword('')
    syncUrl({ q: null })
    searchInputRef.current?.focus()
  }
  const handleApplySheet = (selection: TagFilterSelection) => {
    updateFilters(selection)
    syncTagParam(selection.includeTags)
  }
  const handleResetAll = () => {
    setSearchInput('')
    setDebouncedKeyword('')
    setFilters(M.DEFAULT_MARKET_FILTERS)
    lastUrlTagRef.current = ''
    syncUrl({ q: null, tag: null })
  }
  const handleQuickChat = async (item: ApiSchema<'CharacterListItem'>) => {
    if (!user) {
      toast.info('请先登录后即可与角色开启对话')
      openAuthModal('login')
      return
    }
    if (quickChattingId) return
    setQuickChattingId(item.id)
    try {
      const session = await createChatSession({ character_id: item.id })
      navigate(`/chat/${session.id}`)
    } catch (error) {
      toast.error(extractErrorMessage(error, '创建对话会话失败，请稍后重试'))
    } finally {
      setQuickChattingId(null)
    }
  }

  const renderPill = (key: string, label: string, active: boolean, onClick: () => void, cls: string) => (
    <Button key={key} variant="subtle" size="sm" aria-pressed={active} onClick={onClick} className={cls}>
      {label}
    </Button>
  )

  return (
    <div className={L.page}>
      <header className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex min-w-0 flex-col gap-1">
          <h1 className="m-0 text-xl font-semibold tracking-tight text-[var(--naro-text)] md:text-2xl">
            叙梦 Naro · 角色广场
          </h1>
          <p className="m-0 text-xs text-[var(--naro-text-muted)]">
            高密度沉浸式 AI 角色卡库，支持剧情/绅士分区与多维三态标签检索。
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="relative min-w-0 flex-1 sm:w-64 lg:w-80 lg:flex-initial">
            <Search className={L.searchIcon} aria-hidden="true" />
            <Input
              ref={searchInputRef}
              type="search"
              aria-label="搜索角色名称或简介"
              placeholder="搜索角色、世界观或关键词..."
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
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
            variant="ghost"
            size="sm"
            aria-label="打开全局命令搜索"
            onClick={() => setSearchCommandOpen(true)}
            className="hidden h-9 shrink-0 rounded-xl px-2.5 text-xs text-[var(--naro-text-muted)] sm:inline-flex"
          >
            <kbd className="font-mono text-[11px]">⌘K</kbd>
          </Button>
        </div>
      </header>

      <MarketZoneStrip
        isNsfw={filters.isNsfw}
        storyCount={summaryQuery.data?.story_count ?? 0}
        nsfwCount={summaryQuery.data?.nsfw_count ?? 0}
        totalCount={summaryQuery.data?.total_count ?? 0}
        isLoading={summaryQuery.isPending}
        onSelectZone={(nextIsNsfw) => updateFilters({ isNsfw: nextIsNsfw })}
        onCreateCharacter={() => navigate('/studio')}
      />

      <section aria-label="角色广场筛选工具栏" className={L.toolbar}>
        <div className="flex flex-col gap-2.5 lg:flex-row lg:items-center lg:gap-3">
          <div role="group" aria-label="排序方式" className={L.sortGroup}>
            {M.MARKET_SORT_OPTIONS.map((o) => {
              const active = filters.sort === o.value
              const cls = cn('h-7 rounded-lg px-2.5 text-xs', active && P.sortActive)
              return renderPill(o.value, o.label, active, () => handleSortClick(o.value), cls)
            })}
          </div>
          <div role="group" aria-label="快捷热门标签" className={L.hotTagRow}>
            {quickHotTags.map((tag) => {
              const active = filters.includeTags.includes(tag)
              return renderPill(tag, `#${tag}`, active, () => toggleIncludeTag(tag), pillClass(active))
            })}
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-1.5">
            <Button
              variant="ghost"
              size="sm"
              aria-pressed={effectiveFavorited}
              onClick={() => toggleAuthFilter('onlyFavorited')}
              className={cn('h-8 rounded-xl px-2.5 text-xs', effectiveFavorited && P.favoritedActive)}
            >
              <Heart
                className={cn('h-3.5 w-3.5', effectiveFavorited && 'fill-rose-400 text-rose-400')}
                aria-hidden="true"
              />
              只看收藏
            </Button>
            <Button
              variant="ghost"
              size="sm"
              aria-pressed={effectiveFollowing}
              onClick={() => toggleAuthFilter('onlyFollowing')}
              className={cn('h-8 rounded-xl px-2.5 text-xs', effectiveFollowing && P.active)}
            >
              <HeartHandshake className="h-3.5 w-3.5" aria-hidden="true" />
              仅看关注
            </Button>
            <Button
              variant={activeAdvancedCount > 0 ? 'amber' : 'ghost'}
              size="sm"
              onClick={() => setTagSheetOpen(true)}
              className="h-8 rounded-xl px-3 text-xs"
            >
              <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
              筛选
              {activeAdvancedCount > 0 ? (
                <span className="rounded-full bg-black/25 px-1.5 py-0.5 text-[11px] font-semibold tabular-nums">
                  {activeAdvancedCount}
                </span>
              ) : null}
            </Button>
          </div>
        </div>
        <div role="group" aria-label="题材分类筛选" className={L.categoryRow}>
          {M.MARKET_CATEGORIES.map((c) =>
            renderPill(
              c.value || 'all',
              c.label,
              filters.category === c.value,
              () => updateFilters({ category: c.value }),
              pillClass(filters.category === c.value, 'px-3'),
            ),
          )}
        </div>
        {activeChips.length > 0 ? (
          <div className="flex flex-wrap items-center gap-1.5">
            {activeChips.map((chip) => (
              <Button
                key={chip.key}
                variant="subtle"
                size="sm"
                aria-label={chip.ariaLabel}
                onClick={() => removeChip(chip)}
                className={cn('h-7 rounded-full border px-2.5 text-[11px]', chip.toneClass)}
              >
                {chip.label}
                <X className="h-3 w-3" aria-hidden="true" />
              </Button>
            ))}
            <Button variant="subtle" size="sm" onClick={handleResetAll} className="h-7 px-2 text-xs">
              清空全部筛选
            </Button>
          </div>
        ) : null}
      </section>

      {charactersQuery.isPending ? (
        <section aria-label="角色列表加载中" className={M.MARKET_POSTER_GRID_CLASS}>
          {M.MARKET_SKELETON_KEYS.map((key) => (
            <Skeleton key={key} className="aspect-[3/4] w-full rounded-2xl border border-white/[0.06]" />
          ))}
        </section>
      ) : charactersQuery.isError ? (
        <section role="alert" className={L.errorPanel}>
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
              ? '尝试调整关键词、切换内容分区或放宽标签与精确查找条件。'
              : '成为第一位在叙梦 Naro 发布沉浸式角色卡的创作者。'
          }
          action={
            <>
              {hasActiveFilters ? (
                <Button variant="ghost" size="sm" onClick={handleResetAll}>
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
              M.MARKET_POSTER_GRID_CLASS,
              'transition-opacity duration-150',
              charactersQuery.isFetching && !charactersQuery.isFetchingNextPage && 'opacity-75',
            )}
          >
            {items.map((item) => (
              <CharacterPosterCard
                key={item.id}
                item={item}
                selectedTags={filters.includeTags}
                quickChatPending={quickChattingId === item.id}
                onTagClick={toggleIncludeTag}
                onCreatorClick={(name) => updateFilters({ creatorName: filters.creatorName === name ? '' : name })}
                onQuickChat={(target) => void handleQuickChat(target)}
              />
            ))}
          </section>
          <footer className={L.footer}>
            <span className="tabular-nums">
              已展示 <strong className="font-semibold text-[var(--naro-text)]">{items.length}</strong> / {total} 位角色
            </span>
            {charactersQuery.hasNextPage ? (
              <Button
                variant="ghost"
                size="md"
                loading={charactersQuery.isFetchingNextPage}
                disabled={charactersQuery.isPlaceholderData}
                onClick={() => void charactersQuery.fetchNextPage()}
                className="min-w-36 rounded-full"
              >
                加载更多
              </Button>
            ) : (
              <span className="text-[11px] text-[var(--naro-text-muted)]">已浏览全部匹配角色 · 已到底</span>
            )}
          </footer>
        </>
      )}

      <TagFilterSheet
        open={tagSheetOpen}
        onOpenChange={setTagSheetOpen}
        includeTags={filters.includeTags}
        excludeTags={filters.excludeTags}
        creatorName={filters.creatorName}
        characterId={filters.characterId}
        onApply={handleApplySheet}
      />
    </div>
  )
}
