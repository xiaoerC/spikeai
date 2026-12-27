import type { CharacterListQuery } from '@/services/characterApi'
import type { ContentZonePreference } from '@/stores/uiStore'
import type { ApiSchema } from '@/types/api'

/** 全局快捷键 `/` 触发角色广场搜索框聚焦的自定义窗口事件名。 */
export const MARKET_FOCUS_SEARCH_EVENT = 'naro:focus-market-search'

/** 角色广场单页默认加载条数。 */
export const MARKET_PAGE_SIZE = 20

/** 角色广场骨架屏占位数量。 */
export const MARKET_SKELETON_COUNT = 8

/** 角色广场骨架屏占位键集合。 */
export const MARKET_SKELETON_KEYS: ReadonlyArray<string> = Array.from(
  { length: MARKET_SKELETON_COUNT },
  (_, idx) => `market-skeleton-${idx}`,
)

/** 3:4 角色海报四断点响应式网格类名（移动 2 列 / 平板 3 列 / 桌面 4 列 / 宽屏 5 列）。 */
export const MARKET_POSTER_GRID_CLASS = 'grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-5'

/** 角色广场搜索防抖毫秒数。 */
export const MARKET_SEARCH_DEBOUNCE_MS = 300

/** 三态标签筛选器状态枚举：忽略、必含、排除。 */
export type TagTriState = 'ignore' | 'include' | 'exclude'

/** 角色广场排序维度（派生自 OpenAPI 查询参数契约）。 */
export type MarketSortValue = NonNullable<CharacterListQuery['sort']>

export interface MarketCategoryOption {
  value: string
  label: string
}

export interface MarketSortOption {
  value: MarketSortValue
  label: string
}

export interface MarketTagGroup {
  id: string
  label: string
  tags: ReadonlyArray<string>
}

export interface MarketActiveFilterChip {
  key: string
  kind: 'include' | 'exclude' | 'creator' | 'character'
  value: string
  label: string
  ariaLabel: string
  toneClass: string
}

/** 角色广场通用胶囊激活与默认样式类名。 */
export const MARKET_PILL_STYLES = {
  active: 'border-amber-400/45 bg-[var(--naro-amber-soft)] font-semibold text-[var(--naro-amber-bright)]',
  idle: 'border-white/[0.08] bg-white/[0.03] text-[var(--naro-text-secondary)] hover:border-white/[0.18]',
  sortActive: 'bg-[var(--naro-amber-soft)] font-semibold text-[var(--naro-amber-bright)]',
  favoritedActive: 'border-rose-400/45 bg-rose-500/15 text-rose-200',
} as const

/** 角色广场主页面工具栏与状态区块共享样式常量。 */
export const MARKET_LAYOUT_STYLES = {
  page: 'mx-auto flex w-full max-w-[1600px] flex-col gap-4 md:gap-5',
  toolbar: 'flex flex-col gap-2.5 border-b border-white/[0.08] pb-3.5',
  sortGroup:
    'naro-scrollbar-none inline-flex shrink-0 items-center gap-0.5 self-start overflow-x-auto rounded-xl border border-white/[0.08] bg-white/[0.03] p-1',
  hotTagRow: 'naro-scrollbar-none flex min-w-0 flex-1 items-center gap-1.5 overflow-x-auto',
  categoryRow: 'naro-scrollbar-none flex items-center gap-1.5 overflow-x-auto sm:flex-wrap',
  errorPanel:
    'flex flex-col items-center justify-center gap-3 rounded-2xl border border-red-400/25 bg-[var(--naro-danger-soft)] px-6 py-12 text-center',
  footer:
    'flex flex-col items-center justify-center gap-2.5 border-t border-white/[0.08] pt-5 text-xs text-[var(--naro-text-muted)]',
  searchIcon: 'pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[var(--naro-text-muted)]',
} as const

/** 角色海报卡片共享布局与微胶囊样式常量。 */
export const POSTER_CARD_STYLES = {
  frame:
    '@container group relative aspect-[3/4] w-full min-w-0 overflow-hidden rounded-2xl border border-white/[0.08] bg-[var(--naro-surface)] shadow-[0_10px_28px_rgba(0,0,0,0.45)] transition-all duration-200 hover:-translate-y-0.5 hover:border-amber-400/35 hover:shadow-[0_18px_40px_rgba(0,0,0,0.62)] focus-within:border-amber-400/50 focus-within:ring-2 focus-within:ring-amber-400/50',
  scrim:
    'pointer-events-none absolute inset-0 bg-[linear-gradient(to_bottom,rgba(0,0,0,0.36)_0%,transparent_28%,rgba(9,9,11,0.66)_68%,#09090b_100%)]',
  creatorBase:
    'h-6 max-w-[58%] rounded-full border border-white/[0.14] bg-black/55 px-2 text-[10px] font-medium text-[var(--naro-text)] backdrop-blur-md @[210px]:px-2.5 @[210px]:text-[11px]',
  creatorHover: 'pointer-events-auto hover:border-amber-400/45 hover:bg-black/75 hover:text-[var(--naro-amber-bright)]',
  hotPill:
    'inline-flex items-center gap-1 rounded-full border border-amber-400/30 bg-black/60 px-2 py-0.5 text-[10px] font-semibold tabular-nums text-[var(--naro-amber-bright)] backdrop-blur-md @[210px]:text-[11px]',
  tagBase: 'pointer-events-auto h-6 max-w-[6.25rem] rounded-full border px-2 text-[10px] font-medium backdrop-blur-xs',
  tagActive: 'border-amber-400/50 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
  tagIdle:
    'border-white/[0.14] bg-black/55 text-[var(--naro-text-secondary)] hover:border-amber-400/45 hover:bg-amber-500/20 hover:text-[var(--naro-amber-bright)]',
} as const

/** 角色广场题材分类胶囊清单。 */
export const MARKET_CATEGORIES: ReadonlyArray<MarketCategoryOption> = [
  { value: '', label: '全部' },
  { value: 'fantasy', label: '奇幻' },
  { value: 'modern', label: '现代' },
  { value: 'sci-fi', label: '科幻' },
  { value: 'ancient', label: '古风' },
  { value: 'suspense', label: '悬疑' },
  { value: 'anime', label: '二次元' },
  { value: 'drama', label: '剧情' },
]

const CATEGORY_LABEL_LOOKUP: ReadonlyMap<string, string> = new Map(
  MARKET_CATEGORIES.filter((item) => item.value !== '').map((item) => [item.value, item.label]),
)

/** 将后端题材分类标识映射为可读中文名称，未知值原样透传。 */
export function getCategoryLabel(category: string): string {
  const normalized = category.trim()
  if (!normalized) return '综合'
  return CATEGORY_LABEL_LOOKUP.get(normalized) ?? normalized
}

/** 角色广场多维排序选项清单。 */
export const MARKET_SORT_OPTIONS: ReadonlyArray<MarketSortOption> = [
  { value: 'hot', label: '热度' },
  { value: 'trend', label: '趋势' },
  { value: 'latest', label: '最新' },
  { value: 'rating', label: '评分' },
  { value: 'random', label: '随机' },
]

/** 摘要接口未返回热门标签时的快捷标签回落清单。 */
export const MARKET_FALLBACK_HOT_TAGS: ReadonlyArray<string> = [
  '剧情',
  '世界书',
  '多结局',
  '赛博朋克',
  '甜宠治愈',
  '高自由度',
  '古风',
]

/** 高级筛选抽屉的分组标签目录。 */
export const MARKET_TAG_GROUPS: ReadonlyArray<MarketTagGroup> = [
  { id: 'genre', label: '题材', tags: ['剧情', '世界', '都市', '科幻', '古风', '奇幻冒险', '悬疑推理', '校园日常'] },
  { id: 'relation', label: '关系', tags: ['纯爱', '甜宠治愈', '宿命纠葛', '群像剧'] },
  { id: 'persona', label: '角色', tags: ['反差萌', '冷艳御姐', '少年侦探', '人工智能'] },
  { id: 'gameplay', label: '玩法', tags: ['RPG', '模拟器', '养成', '高自由度', '多结局', '世界书', '慢热长线'] },
  { id: 'style', label: '风格', tags: ['赛博朋克', '克苏鲁', '暗黑宿命', '星际机甲'] },
]

/** 高级筛选抽屉全部预设标签扁平清单。 */
export const MARKET_PRESET_TAGS: ReadonlyArray<string> = MARKET_TAG_GROUPS.flatMap((group) => group.tags)

const PRESET_TAG_SET = new Set<string>(MARKET_PRESET_TAGS)

/** 三态标签视觉与无障碍描述映射表。 */
export const TAG_TRI_STATE_META: Record<TagTriState, { label: string; prefix: string; className: string }> = {
  ignore: {
    label: '忽略',
    prefix: '',
    className:
      'border-white/[0.1] bg-white/[0.03] text-[var(--naro-text-secondary)] hover:border-white/[0.2] hover:bg-white/[0.07]',
  },
  include: {
    label: '已必含',
    prefix: '+',
    className: 'border-amber-400/45 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)] hover:bg-amber-500/20',
  },
  exclude: {
    label: '已排除',
    prefix: '-',
    className: 'border-red-400/45 bg-[var(--naro-danger-soft)] text-[var(--naro-danger)] hover:bg-red-500/20',
  },
}

/** 标准 36 位 UUID 格式校验正则。 */
export const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

/** 判断字符串是否符合标准 UUID 格式。 */
export function isValidUuid(value: string): boolean {
  return UUID_PATTERN.test(value.trim())
}

/** 将全局内容分区偏好映射为后端 `is_nsfw` 查询三态值。 */
export function contentZoneToIsNsfw(zone: ContentZonePreference): boolean | null {
  if (zone === 'story') return false
  if (zone === 'nsfw') return true
  return null
}

/** 计算指定标签在当前包含/排除列表中的三态值。 */
export function getTagTriState(
  tag: string,
  includeList: ReadonlyArray<string>,
  excludeList: ReadonlyArray<string>,
): TagTriState {
  if (includeList.includes(tag)) return 'include'
  if (excludeList.includes(tag)) return 'exclude'
  return 'ignore'
}

/** 按「忽略 → 必含 → 排除 → 忽略」顺序推进三态标签状态。 */
export function cycleTagTriState(current: TagTriState): TagTriState {
  if (current === 'ignore') return 'include'
  if (current === 'include') return 'exclude'
  return 'ignore'
}

/** 按关键词实时过滤分组标签目录。 */
export function filterMarketTagGroups(query: string): MarketTagGroup[] {
  const normalized = query.trim().toLowerCase()
  if (!normalized) return [...MARKET_TAG_GROUPS]
  return MARKET_TAG_GROUPS.map((group) => ({
    ...group,
    tags: group.tags.filter((tag) => tag.toLowerCase().includes(normalized)),
  })).filter((group) => group.tags.length > 0)
}

/** 提取不在预设目录中的自定义已选标签并按关键词过滤。 */
export function extractCustomSelectedTags(
  includeList: ReadonlyArray<string>,
  excludeList: ReadonlyArray<string>,
  query: string,
): string[] {
  const normalized = query.trim().toLowerCase()
  const seen = new Set<string>()
  return [...includeList, ...excludeList].filter((tag) => {
    if (PRESET_TAG_SET.has(tag) || seen.has(tag)) return false
    if (normalized && !tag.toLowerCase().includes(normalized)) return false
    seen.add(tag)
    return true
  })
}

/** 安全修补角色广场 URL 查询参数 `?q=` 与 `?tag=`。 */
export function patchMarketSearchParams(
  prev: URLSearchParams,
  patch: { q?: string | null; tag?: string | null },
): URLSearchParams {
  const next = new URLSearchParams(prev)
  if (patch.q !== undefined) {
    if (patch.q) next.set('q', patch.q)
    else next.delete('q')
  }
  if (patch.tag !== undefined) {
    if (patch.tag) next.set('tag', patch.tag)
    else next.delete('tag')
  }
  return next
}

/** 角色广场主筛选状态模型。 */
export interface MarketFilterState {
  isNsfw: boolean | null
  category: string
  sort: MarketSortValue
  onlyFollowing: boolean
  onlyFavorited: boolean
  includeTags: string[]
  excludeTags: string[]
  creatorName: string
  characterId: string
}

/** 角色广场默认筛选状态。 */
export const DEFAULT_MARKET_FILTERS: MarketFilterState = {
  isNsfw: null,
  category: '',
  sort: 'hot',
  onlyFollowing: false,
  onlyFavorited: false,
  includeTags: [],
  excludeTags: [],
  creatorName: '',
  characterId: '',
}

/** 根据用户内容分区偏好与 URL 初始标签构建广场初始筛选状态。 */
export function createInitialMarketFilters(
  contentZone: ContentZonePreference,
  initialTag?: string | null,
): MarketFilterState {
  const normalizedTag = initialTag?.trim() ?? ''
  return {
    ...DEFAULT_MARKET_FILTERS,
    isNsfw: contentZoneToIsNsfw(contentZone),
    includeTags: normalizedTag ? [normalizedTag] : [],
  }
}

/** 统计高级筛选弹窗中生效的条件总数（标签包含/排除与精确查找）。 */
export function countActiveAdvancedFilters(filters: MarketFilterState): number {
  return (
    filters.includeTags.length +
    filters.excludeTags.length +
    (filters.creatorName.trim() ? 1 : 0) +
    (filters.characterId.trim() ? 1 : 0)
  )
}

/** 判断角色广场当前是否存在任意激活筛选条件。 */
export function hasActiveMarketFilters(filters: MarketFilterState, keyword: string, isAuthenticated: boolean): boolean {
  return Boolean(
    keyword ||
      filters.category ||
      filters.isNsfw !== null ||
      countActiveAdvancedFilters(filters) > 0 ||
      (isAuthenticated && (filters.onlyFollowing || filters.onlyFavorited)),
  )
}

/** 优先使用摘要接口返回的热门标签，空列表时回落内置常用标签。 */
export function resolveQuickHotTags(summary?: ApiSchema<'CharacterMarketSummaryData'>): ReadonlyArray<string> {
  const serverTags = (summary?.hot_tags ?? []).map((entry) => entry.tag.trim()).filter(Boolean)
  return serverTags.length > 0 ? serverTags : MARKET_FALLBACK_HOT_TAGS
}

/** 未登录点击受保护筛选按钮时的提示文案。 */
export const MARKET_AUTH_FILTER_TIPS = {
  onlyFavorited: '请先登录后查看已收藏的角色',
  onlyFollowing: '请先登录后查看已关注创作者的角色',
} as const

/** 将 URL `?tag=` 合并入筛选状态的必含标签（去重并从排除列表移除）。 */
export function mergeUrlTagIntoFilters(filters: MarketFilterState, urlTag: string): MarketFilterState {
  if (!urlTag) return filters
  return {
    ...filters,
    includeTags: filters.includeTags.includes(urlTag) ? filters.includeTags : [...filters.includeTags, urlTag],
    excludeTags: filters.excludeTags.filter((item) => item !== urlTag),
  }
}

/** 切换某个标签的必含状态（选中时同时从排除列表移除）。 */
export function toggleIncludeTagInFilters(filters: MarketFilterState, rawTag: string): MarketFilterState {
  const tag = rawTag.trim()
  if (!tag) return filters
  const exists = filters.includeTags.includes(tag)
  return {
    ...filters,
    includeTags: exists ? filters.includeTags.filter((item) => item !== tag) : [...filters.includeTags, tag],
    excludeTags: filters.excludeTags.filter((item) => item !== tag),
  }
}

/** 移除单枚已激活高级筛选芯片并返回更新后的筛选状态。 */
export function removeFilterChipFromState(filters: MarketFilterState, chip: MarketActiveFilterChip): MarketFilterState {
  if (chip.kind === 'include') return toggleIncludeTagInFilters(filters, chip.value)
  if (chip.kind === 'exclude') return { ...filters, excludeTags: filters.excludeTags.filter((t) => t !== chip.value) }
  if (chip.kind === 'creator') return { ...filters, creatorName: '' }
  return { ...filters, characterId: '' }
}

/** 根据当前筛选状态、关键词与登录态构建后端角色列表基础查询参数（不含页码）。 */
export function buildMarketBaseQuery(
  filters: MarketFilterState,
  keyword: string,
  isAuthenticated: boolean,
): Omit<CharacterListQuery, 'page'> {
  return {
    keyword: keyword || undefined,
    category: filters.category || undefined,
    is_nsfw: filters.isNsfw === null ? undefined : filters.isNsfw,
    include_tags: filters.includeTags.length > 0 ? filters.includeTags : undefined,
    exclude_tags: filters.excludeTags.length > 0 ? filters.excludeTags : undefined,
    sort: filters.sort,
    creator_name: filters.creatorName || undefined,
    character_id: filters.characterId || undefined,
    only_following: isAuthenticated && filters.onlyFollowing ? true : undefined,
    only_favorited: isAuthenticated && filters.onlyFavorited ? true : undefined,
    page_size: MARKET_PAGE_SIZE,
  }
}

/** 构建可逐项移除的高级筛选条件标签芯片列表。 */
export function buildActiveFilterChips(filters: MarketFilterState): MarketActiveFilterChip[] {
  const chips: MarketActiveFilterChip[] = [
    ...filters.includeTags.map((tag) => ({
      key: `inc-${tag}`,
      kind: 'include' as const,
      value: tag,
      label: `+ #${tag}`,
      ariaLabel: `移除必含标签 ${tag}`,
      toneClass: 'border-amber-400/35 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
    })),
    ...filters.excludeTags.map((tag) => ({
      key: `exc-${tag}`,
      kind: 'exclude' as const,
      value: tag,
      label: `- #${tag}`,
      ariaLabel: `移除排除标签 ${tag}`,
      toneClass: 'border-red-400/35 bg-[var(--naro-danger-soft)] text-[var(--naro-danger)]',
    })),
  ]
  if (filters.creatorName) {
    chips.push({
      key: `creator-${filters.creatorName}`,
      kind: 'creator',
      value: filters.creatorName,
      label: `作者 @${filters.creatorName}`,
      ariaLabel: `移除创作者筛选 ${filters.creatorName}`,
      toneClass: 'border-white/[0.16] bg-white/[0.05] text-[var(--naro-text)]',
    })
  }
  if (filters.characterId) {
    chips.push({
      key: `char-${filters.characterId}`,
      kind: 'character',
      value: filters.characterId,
      label: `ID ${filters.characterId.slice(0, 8)}…`,
      ariaLabel: '移除角色卡 UUID 筛选',
      toneClass: 'border-white/[0.16] bg-white/[0.05] font-mono text-[var(--naro-text)]',
    })
  }
  return chips
}

/** 合并多页角色列表并按角色 ID 去重，避免随机排序或翻页期间产生重复卡片。 */
export function dedupeCharactersById(
  pages: ReadonlyArray<ApiSchema<'PaginatedData_CharacterListItem_'>>,
): ApiSchema<'CharacterListItem'>[] {
  const seen = new Set<string>()
  const merged: ApiSchema<'CharacterListItem'>[] = []
  for (const page of pages) {
    for (const item of page.items ?? []) {
      if (!seen.has(item.id)) {
        seen.add(item.id)
        merged.push(item)
      }
    }
  }
  return merged
}
