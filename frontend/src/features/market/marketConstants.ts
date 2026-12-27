import type { CharacterListQuery } from '@/services/characterApi'

/** 全局快捷键 `/` 触发角色广场搜索框聚焦的自定义窗口事件名。 */
export const MARKET_FOCUS_SEARCH_EVENT = 'naro:focus-market-search'

/** 角色广场单页默认条数。 */
export const MARKET_PAGE_SIZE = 20

/** 角色广场骨架屏占位数量。 */
export const MARKET_SKELETON_COUNT = 8

/** 角色广场骨架屏占位键集合。 */
export const MARKET_SKELETON_KEYS: ReadonlyArray<string> = Array.from(
  { length: MARKET_SKELETON_COUNT },
  (_, idx) => `market-skeleton-${idx}`,
)

/** 3:4 角色海报响应式网格类名。 */
export const MARKET_POSTER_GRID_CLASS = 'grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-5'

/** 角色广场搜索防抖毫秒数。 */
export const MARKET_SEARCH_DEBOUNCE_MS = 300

/** 三态标签筛选器状态枚举：忽略、包含、排除。 */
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
  { value: 'hot', label: '热门' },
  { value: 'latest', label: '最新' },
  { value: 'rating', label: '评分' },
  { value: 'chats', label: '对话' },
]

/** 三态标签筛选面板的常用推荐标签清单。 */
export const MARKET_PRESET_TAGS: ReadonlyArray<string> = [
  '奇幻冒险',
  '赛博朋克',
  '克苏鲁',
  '古风权谋',
  '校园日常',
  '悬疑推理',
  '甜宠治愈',
  '暗黑宿命',
  '多结局',
  '世界书',
  '高自由度',
  '慢热长线',
  '群像剧',
  '反差萌',
  '星际机甲',
  '都市异能',
]

/** 按「忽略 → 包含 → 排除 → 忽略」顺序推进三态标签状态。 */
export function cycleTagTriState(current: TagTriState): TagTriState {
  if (current === 'ignore') return 'include'
  if (current === 'include') return 'exclude'
  return 'ignore'
}

export interface MarketFilterState {
  category: string
  sort: MarketSortValue
  onlyFollowing: boolean
  includeTags: string[]
  excludeTags: string[]
  page: number
}

/** 角色广场默认筛选状态。 */
export const DEFAULT_MARKET_FILTERS: MarketFilterState = {
  category: '',
  sort: 'hot',
  onlyFollowing: false,
  includeTags: [],
  excludeTags: [],
  page: 1,
}
