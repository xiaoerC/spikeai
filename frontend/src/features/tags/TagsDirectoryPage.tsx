import { useQuery } from '@tanstack/react-query'
import {
  AlertTriangle,
  ArrowUpRight,
  Compass,
  Hash,
  Layers,
  MessageSquare,
  RefreshCw,
  Search,
  Sparkles,
  Trophy,
  X,
} from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton, SurfaceCard } from '@/components/primitives/Card'
import { Input } from '@/components/primitives/Input'
import { getCategoryLabel } from '@/features/market/marketConstants'
import { fetchCommunityTagsDirectory } from '@/services/communityApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'
import { formatCompactNumber } from '@/utils/sanitize'

const CATEGORY_SKEL_KEYS = Array.from({ length: 8 }, (_, idx) => `cat-skel-${idx}`)
const TAG_SKEL_KEYS = Array.from({ length: 10 }, (_, idx) => `tag-skel-${idx}`)
const CATEGORY_GRID_CLASS = 'grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4'

function formatIntegerCount(value: number | null | undefined): string {
  const safe = Number.isFinite(Number(value)) ? Math.max(0, Math.round(Number(value))) : 0
  return safe.toLocaleString('zh-CN')
}

function CategorySpotlightCard({ item }: { item: ApiSchema<'CommunityCategoryItem'> }) {
  const [coverFailed, setCoverFailed] = useState(false)
  const label = getCategoryLabel(item.category)
  const coverUrl = item.sample_cover_url?.trim() || ''
  const monogram = (label.trim().slice(0, 1) || '梦').toUpperCase()
  const count = item.character_count ?? 0
  const sampleName = item.sample_character_name?.trim() || ''

  return (
    <Link
      to={`/?category=${encodeURIComponent(item.category)}`}
      aria-label={`浏览 ${label} 题材专题（${count} 张公开作品）`}
      className={cn(
        'group relative flex min-h-44 min-w-0 flex-col justify-between overflow-hidden rounded-2xl border border-white/[0.08] bg-[var(--naro-surface)] p-4',
        'shadow-[0_12px_30px_rgba(0,0,0,0.45)] transition-all duration-200 hover:-translate-y-0.5 hover:border-amber-400/40',
        'hover:shadow-[0_18px_40px_rgba(0,0,0,0.62)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400/60',
      )}
    >
      {coverUrl && !coverFailed ? (
        <img
          src={coverUrl}
          alt={`${label} 题材代表封面`}
          loading="lazy"
          decoding="async"
          onError={() => setCoverFailed(true)}
          className="pointer-events-none absolute inset-0 h-full w-full object-cover opacity-55 transition-transform duration-300 group-hover:scale-105"
        />
      ) : (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(120%_110%_at_18%_12%,rgba(245,158,11,0.22),rgba(20,18,16,0.92)_56%,rgba(9,9,11,0.98)_100%)]"
        >
          <span className="absolute right-4 bottom-2 select-none font-serif text-7xl font-semibold text-amber-200/10 transition-transform duration-300 group-hover:scale-105">
            {monogram}
          </span>
        </div>
      )}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-[linear-gradient(180deg,rgba(9,9,11,0.36)_0%,rgba(9,9,11,0.72)_54%,rgba(9,9,11,0.96)_100%)]"
      />

      <div className="relative z-10 flex items-center justify-between gap-2">
        <span className="rounded-full border border-white/[0.14] bg-black/55 px-2.5 py-0.5 text-[10px] font-medium uppercase tracking-wider text-[var(--naro-text-secondary)] backdrop-blur-md">
          {item.category}
        </span>
        <span className="rounded-full border border-amber-400/35 bg-black/60 px-2.5 py-0.5 text-xs font-semibold tabular-nums text-[var(--naro-amber-bright)] backdrop-blur-md">
          {formatIntegerCount(count)} 张
        </span>
      </div>

      <div className="relative z-10 flex flex-col gap-1.5">
        <div className="flex items-center justify-between gap-2">
          <h3 className="m-0 truncate text-lg font-bold tracking-tight text-[var(--naro-text)] transition-colors group-hover:text-[var(--naro-amber-bright)]">
            {label}
          </h3>
          <ArrowUpRight
            className="h-4 w-4 shrink-0 text-[var(--naro-text-muted)] transition-transform duration-200 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-[var(--naro-amber-bright)]"
            aria-hidden="true"
          />
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs tabular-nums text-[var(--naro-text-secondary)]">
          <span className="inline-flex items-center gap-1">
            <MessageSquare className="h-3.5 w-3.5 shrink-0 text-amber-400" aria-hidden="true" />
            {formatCompactNumber(item.total_chats ?? 0)} 次对话
          </span>
          {sampleName ? <span className="truncate text-[var(--naro-text-muted)]">代表 · {sampleName}</span> : null}
        </div>
      </div>
    </Link>
  )
}

function TagsDirectorySkeleton() {
  return (
    <section aria-label="题材与标签目录加载中" className="flex flex-col gap-6">
      <div className={CATEGORY_GRID_CLASS}>
        {CATEGORY_SKEL_KEYS.map((key) => (
          <Skeleton key={key} className="h-44 w-full rounded-2xl border border-white/[0.06]" />
        ))}
      </div>
      <SurfaceCard className="flex flex-wrap gap-2.5 p-5">
        {TAG_SKEL_KEYS.map((key) => (
          <Skeleton key={key} className="h-9 w-24 rounded-full" />
        ))}
      </SurfaceCard>
    </section>
  )
}

/**
 * 叙梦 Naro 全站题材分类专题与热门标签目录页（`/tags`）。
 * 展示全站公开角色卡总数、代表封面题材专题卡与热门标签云，支持本地实时关键词过滤并直达角色广场筛选。
 */
export function TagsDirectoryPage() {
  const navigate = useNavigate()
  const [keyword, setKeyword] = useState('')

  const query = useQuery({
    queryKey: queryKeys.tagsDirectory(),
    queryFn: ({ signal }) => fetchCommunityTagsDirectory(signal),
    staleTime: 60_000,
  })

  const categories = query.data?.categories ?? []
  const tags = query.data?.tags ?? []
  const q = keyword.trim().toLowerCase()
  const filteredCategories = q
    ? categories.filter(
        (cat) =>
          getCategoryLabel(cat.category).toLowerCase().includes(q) ||
          cat.category.toLowerCase().includes(q) ||
          (cat.sample_character_name ?? '').toLowerCase().includes(q),
      )
    : categories
  const filteredTags = q ? tags.filter((item) => item.tag.toLowerCase().includes(q)) : tags
  const hasAnyData = categories.length > 0 || tags.length > 0
  const hasMatches = filteredCategories.length > 0 || filteredTags.length > 0

  return (
    <div className="mx-auto flex w-full max-w-[1600px] flex-col gap-6">
      <SurfaceCard className="naro-ambient-aura flex flex-col gap-4 p-5 sm:p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div className="flex min-w-0 flex-col gap-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="amber" className="gap-1">
                <Sparkles className="h-3 w-3" aria-hidden="true" />
                全站题材索引
              </Badge>
              {query.data ? (
                <span className="inline-flex items-center gap-1.5 text-xs tabular-nums text-[var(--naro-text-secondary)]">
                  <span>全站公开作品</span>
                  <strong className="font-semibold text-[var(--naro-amber-bright)]">
                    {formatIntegerCount(query.data.total_published_characters)} 张
                  </strong>
                </span>
              ) : null}
            </div>
            <h1 className="m-0 text-xl font-semibold tracking-tight text-[var(--naro-text)] sm:text-2xl">
              叙梦 Naro · 题材与标签专题
            </h1>
            <p className="m-0 text-xs text-[var(--naro-text-secondary)] sm:text-sm">
              按题材世界观与高频标签发现心仪角色卡，点击任意卡片或胶囊即可联动广场精准筛选。
            </p>
          </div>

          <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
            <div className="relative min-w-0 flex-1 sm:w-72 lg:w-80 lg:flex-initial">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[var(--naro-text-muted)]"
                aria-hidden="true"
              />
              <Input
                type="search"
                aria-label="过滤题材与标签"
                placeholder="实时过滤题材名称、代表角色或标签..."
                value={keyword}
                onChange={(e) => setKeyword(e.target.value)}
                className="h-9 pr-9 pl-9 text-xs sm:text-sm"
              />
              {keyword ? (
                <Button
                  variant="subtle"
                  size="icon"
                  aria-label="清空过滤关键词"
                  onClick={() => setKeyword('')}
                  className="absolute top-1/2 right-1 h-7 w-7 -translate-y-1/2 rounded-lg"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </Button>
              ) : null}
            </div>
            <Link
              to="/leaderboards"
              className="inline-flex h-9 shrink-0 items-center justify-center gap-1.5 rounded-xl border border-white/[0.1] bg-white/[0.04] px-3 text-xs font-medium text-[var(--naro-text-secondary)] transition-colors hover:border-amber-400/35 hover:text-[var(--naro-amber-bright)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400/60"
            >
              <Trophy className="h-3.5 w-3.5" aria-hidden="true" />
              <span>社区风云榜</span>
            </Link>
          </div>
        </div>
      </SurfaceCard>

      {query.isPending ? (
        <TagsDirectorySkeleton />
      ) : query.isError ? (
        <section
          role="alert"
          className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-red-400/25 bg-[var(--naro-danger-soft)] px-6 py-12 text-center"
        >
          <AlertTriangle className="h-7 w-7 text-[var(--naro-danger)]" aria-hidden="true" />
          <h2 className="m-0 text-sm font-semibold text-[var(--naro-text)]">加载题材与标签目录失败</h2>
          <p className="m-0 max-w-md text-xs text-red-200/90">
            {extractErrorMessage(query.error, '专题目录暂不可用，请稍后重试')}
          </p>
          <Button variant="primary" size="sm" loading={query.isFetching} onClick={() => void query.refetch()}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            重试
          </Button>
        </section>
      ) : !hasAnyData ? (
        <EmptyState
          icon={<Compass className="h-5 w-5" aria-hidden="true" />}
          title="全站暂未汇总公开题材与标签"
          description="待公开角色卡上架后，此处将自动聚合题材专题与热门标签云。"
          action={
            <Button variant="primary" size="sm" onClick={() => navigate('/')}>
              前往角色广场
            </Button>
          }
        />
      ) : !hasMatches ? (
        <EmptyState
          icon={<Search className="h-5 w-5" aria-hidden="true" />}
          title="未找到匹配的题材或标签"
          description={`未检索到包含「${keyword.trim()}」的题材分类或热门标签，请尝试更换关键词。`}
          action={
            <Button variant="ghost" size="sm" onClick={() => setKeyword('')}>
              清空过滤关键词
            </Button>
          }
        />
      ) : (
        <div className="flex flex-col gap-6">
          <section aria-label="题材分类专题" className="flex flex-col gap-3.5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Layers className="h-4 w-4 text-[var(--naro-amber)]" aria-hidden="true" />
                <h2 className="m-0 text-base font-semibold tracking-tight text-[var(--naro-text)]">题材分类专题</h2>
              </div>
              <span className="text-xs tabular-nums text-[var(--naro-text-muted)]">
                匹配 {filteredCategories.length} 项题材
              </span>
            </div>
            {filteredCategories.length > 0 ? (
              <div className={CATEGORY_GRID_CLASS}>
                {filteredCategories.map((cat) => (
                  <CategorySpotlightCard key={cat.category} item={cat} />
                ))}
              </div>
            ) : (
              <p className="m-0 rounded-2xl border border-dashed border-white/[0.08] bg-white/[0.02] px-4 py-6 text-center text-xs text-[var(--naro-text-muted)]">
                当前关键词未匹配题材分类，请查看下方热门标签。
              </p>
            )}
          </section>

          <section aria-label="全站热门标签" className="flex flex-col gap-3.5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Hash className="h-4 w-4 text-[var(--naro-amber)]" aria-hidden="true" />
                <h2 className="m-0 text-base font-semibold tracking-tight text-[var(--naro-text)]">全站热门标签</h2>
              </div>
              <span className="text-xs tabular-nums text-[var(--naro-text-muted)]">
                匹配 {filteredTags.length} 枚标签
              </span>
            </div>
            {filteredTags.length > 0 ? (
              <SurfaceCard className="flex flex-wrap gap-2.5 p-4 sm:p-5">
                {filteredTags.map((item, idx) => (
                  <Link
                    key={item.tag}
                    to={`/?tag=${encodeURIComponent(item.tag)}`}
                    className={cn(
                      'inline-flex items-center gap-2 rounded-full border px-3.5 py-1.5 text-xs font-medium transition-all duration-150',
                      'hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400/60',
                      !q && idx < 6
                        ? 'border-amber-400/35 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)] hover:border-amber-400/60'
                        : 'border-white/[0.1] bg-white/[0.03] text-[var(--naro-text)] hover:border-amber-400/40 hover:bg-white/[0.07] hover:text-[var(--naro-amber-bright)]',
                    )}
                  >
                    <span>#{item.tag}</span>
                    <span className="rounded-full bg-black/40 px-2 py-0.5 text-[11px] font-semibold tabular-nums text-[var(--naro-text-secondary)]">
                      {formatCompactNumber(item.character_count ?? 0)}
                    </span>
                  </Link>
                ))}
              </SurfaceCard>
            ) : (
              <p className="m-0 rounded-2xl border border-dashed border-white/[0.08] bg-white/[0.02] px-4 py-6 text-center text-xs text-[var(--naro-text-muted)]">
                当前关键词未匹配热门标签，可点击上方题材专题浏览。
              </p>
            )}
          </section>
        </div>
      )}
    </div>
  )
}
