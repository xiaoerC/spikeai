import { keepPreviousData, useQuery } from '@tanstack/react-query'
import {
  AlertTriangle,
  ArrowUpRight,
  Award,
  Compass,
  Crown,
  Flame,
  type LucideIcon,
  Medal,
  MessageSquare,
  RefreshCw,
  Tag,
  Trophy,
  Zap,
} from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton, SurfaceCard } from '@/components/primitives/Card'
import { CharacterPosterCard } from '@/features/market/CharacterPosterCard'
import {
  getCategoryLabel,
  MARKET_LAYOUT_STYLES,
  MARKET_PILL_STYLES,
  MARKET_POSTER_GRID_CLASS,
} from '@/features/market/marketConstants'
import { fetchCommunityLeaderboards, type LeaderboardQuery } from '@/services/communityApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'
import { formatCompactNumber, formatDateTime } from '@/utils/sanitize'

type Period = NonNullable<LeaderboardQuery['period']>
type TabId = 'hot' | 'chat' | 'creators'

const LIMIT = 20
const SKEL_TOP = ['p1', 'p2', 'p3'] as const
const SKEL_REST = ['g1', 'g2', 'g3', 'g4', 'g5'] as const
const PERIODS: ReadonlyArray<{ value: Period; label: string }> = [
  { value: 'all', label: '总榜' },
  { value: 'month', label: '月榜' },
  { value: 'week', label: '周榜' },
]
const TABS: ReadonlyArray<{ id: TabId; label: string; desc: string; icon: LucideIcon }> = [
  { id: 'hot', label: '角色热度榜', desc: '综合人气与互动热度实时排行', icon: Flame },
  { id: 'chat', label: '角色畅聊榜', desc: '按累计对话次数与消息轮次排行', icon: MessageSquare },
  { id: 'creators', label: '创作者影响力榜', desc: '按公开作品、粉丝、对话与获赏综合聚合', icon: Crown },
]
const TOP_ICONS: ReadonlyArray<[LucideIcon, string]> = [
  [Crown, 'text-amber-300'],
  [Medal, 'text-zinc-200'],
  [Award, 'text-orange-300'],
]
const TOP_FRAMES = [
  'border-amber-400/50 bg-[radial-gradient(120%_85%_at_50%_0%,rgba(245,158,11,0.2),rgba(18,18,22,0.96)_62%)] shadow-[0_14px_34px_rgba(245,158,11,0.12)]',
  'border-zinc-300/40 bg-[radial-gradient(120%_85%_at_50%_0%,rgba(228,228,231,0.14),rgba(18,18,22,0.96)_62%)]',
  'border-orange-400/45 bg-[radial-gradient(120%_85%_at_50%_0%,rgba(217,119,6,0.18),rgba(18,18,22,0.96)_62%)]',
] as const
const TOP_BADGES = [
  'border-amber-300/60 bg-amber-400/20 text-amber-200',
  'border-zinc-300/50 bg-zinc-200/15 text-zinc-100',
  'border-orange-400/50 bg-orange-500/20 text-orange-200',
] as const
const S = {
  baseFrame: 'border-white/[0.08] bg-[var(--naro-surface)] hover:border-white/[0.16]',
  baseBadge: 'border-white/[0.12] bg-white/[0.05] text-[var(--naro-text-secondary)]',
  rankPill:
    'inline-flex shrink-0 items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-bold tabular-nums',
  charCard: 'flex min-w-0 flex-col gap-2 rounded-2xl border p-2.5 transition-colors sm:p-3',
  link: 'inline-flex min-w-0 items-center gap-1 font-medium text-[var(--naro-text-secondary)] transition-colors hover:text-[var(--naro-amber-bright)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400/60',
  creatorCard:
    'group flex min-w-0 flex-col justify-between gap-3.5 rounded-2xl border p-4 transition-all duration-200 hover:-translate-y-0.5 hover:border-amber-400/45 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400/60',
  tagsLink:
    'inline-flex h-9 items-center gap-1.5 rounded-xl border border-white/[0.1] bg-white/[0.04] px-3 text-xs font-medium text-[var(--naro-text-secondary)] transition-colors hover:border-amber-400/35 hover:text-[var(--naro-amber-bright)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400/60',
  avatarBox: 'shrink-0 overflow-hidden rounded-full border border-white/[0.14] bg-[var(--naro-surface-2)]',
  monogram:
    'flex h-full w-full items-center justify-center bg-gradient-to-br from-amber-500/25 via-[#1a1815] to-[#0c0c10] font-serif text-lg font-semibold text-[var(--naro-amber-bright)]',
  statBox: 'flex min-w-0 flex-col gap-0.5 rounded-xl border border-white/[0.06] bg-black/30 px-2.5 py-2',
  periodGroup: 'inline-flex items-center gap-1 rounded-xl border border-white/[0.08] bg-black/40 p-1',
  tabCount: 'rounded-full px-1.5 py-0.5 text-[10px] font-semibold tabular-nums',
} as const

const rankFrame = (rank: number) => TOP_FRAMES[rank - 1] ?? S.baseFrame

function RankBadge({ rank }: { rank: number }) {
  const iconEntry = TOP_ICONS[rank - 1]
  const Icon = iconEntry?.[0]
  return (
    <span className={cn(S.rankPill, TOP_BADGES[rank - 1] ?? S.baseBadge)}>
      {Icon ? <Icon className={cn('h-3.5 w-3.5 shrink-0', iconEntry[1])} aria-hidden="true" /> : null}
      <span>{rank <= 3 ? `TOP ${rank}` : `#${rank}`}</span>
    </span>
  )
}

function RankedCharacterCard(p: {
  item: ApiSchema<'CharacterListItem'>
  rank: number
  mode: 'hot' | 'chat'
  onNavigate: (to: string) => void
}) {
  const { item, rank, mode, onNavigate } = p
  return (
    <div className={cn(S.charCard, rankFrame(rank))}>
      <div className="flex items-center justify-between gap-2 px-0.5">
        <RankBadge rank={rank} />
        {mode === 'hot' ? (
          <span className="inline-flex min-w-0 items-center gap-1 truncate text-xs font-semibold tabular-nums text-[var(--naro-amber-bright)]">
            <Flame className="h-3.5 w-3.5 shrink-0 text-amber-400" aria-hidden="true" />
            热度 {formatCompactNumber(item.metrics?.hot_score)}
          </span>
        ) : (
          <span className="inline-flex min-w-0 items-center gap-2 truncate text-xs tabular-nums">
            <span className="inline-flex items-center gap-1 font-semibold text-[var(--naro-amber-bright)]">
              <MessageSquare className="h-3.5 w-3.5 shrink-0 text-amber-400" aria-hidden="true" />
              {formatCompactNumber(item.metrics?.chat_count)}
            </span>
            <span className="inline-flex items-center gap-0.5 text-[11px] text-[var(--naro-text-muted)]">
              <Zap className="h-3 w-3 shrink-0 text-[var(--naro-amber)]" aria-hidden="true" />
              {formatCompactNumber(item.metrics?.message_count)} 轮
            </span>
          </span>
        )}
      </div>
      <CharacterPosterCard
        item={item}
        onCreatorClick={() => onNavigate(`/creators/${item.creator_id}`)}
        onTagClick={(tag) => onNavigate(`/?tag=${encodeURIComponent(tag)}`)}
        className="rounded-xl"
      />
      <div className="flex items-center justify-between gap-2 px-0.5 text-xs">
        <Badge tone="outline" className="max-w-[45%] truncate">
          {getCategoryLabel(item.category)}
        </Badge>
        <Link
          to={`/creators/${item.creator_id}`}
          aria-label={`查看创作者 ${item.creator_name} 的主页`}
          className={S.link}
        >
          <span className="truncate">{item.creator_name}</span>
          <ArrowUpRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        </Link>
      </div>
    </div>
  )
}

function CreatorLeaderboardCard(p: { creator: ApiSchema<'CreatorLeaderboardItem'>; rank: number; featured: boolean }) {
  const { creator, rank, featured } = p
  const [imgErr, setImgErr] = useState(false)
  const avatar = creator.avatar_url?.trim() || ''
  const monogram = (creator.username.trim().slice(0, 1) || '梦').toUpperCase()
  const stats = [
    ['公开作品', formatCompactNumber(creator.character_count)],
    ['真实粉丝', formatCompactNumber(creator.follower_count)],
    ['累计对话', formatCompactNumber(creator.total_chats)],
    ['累计获赏', `${formatCompactNumber(creator.total_tips)} 星元`],
  ] as const

  return (
    <Link
      to={`/creators/${creator.user_id}`}
      aria-label={`查看创作者 ${creator.username} 的公开主页`}
      className={cn(S.creatorCard, rankFrame(rank), featured && 'p-5')}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <div className={cn(S.avatarBox, featured ? 'h-13 w-13' : 'h-11 w-11')}>
            {avatar && !imgErr ? (
              <img
                src={avatar}
                alt={`${creator.username} 头像`}
                loading="lazy"
                decoding="async"
                onError={() => setImgErr(true)}
                className="h-full w-full object-cover"
              />
            ) : (
              <span aria-hidden="true" className={S.monogram}>
                {monogram}
              </span>
            )}
          </div>
          <div className="flex min-w-0 flex-col gap-1">
            <div className="flex flex-wrap items-center gap-1.5">
              <h3 className="m-0 truncate text-sm font-bold tracking-tight text-[var(--naro-text)] transition-colors group-hover:text-[var(--naro-amber-bright)] sm:text-base">
                {creator.username}
              </h3>
              <Badge tone="amber" className="px-2 py-0.5 text-[10px] font-bold tabular-nums">
                C{creator.creator_level ?? 1}
              </Badge>
            </div>
            <p className="m-0 line-clamp-2 text-xs leading-relaxed text-[var(--naro-text-secondary)]">
              {creator.bio?.trim() || '正在构筑沉浸式角色世界观与多分支叙事作品。'}
            </p>
          </div>
        </div>
        <RankBadge rank={rank} />
      </div>
      <dl className="m-0 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {stats.map(([label, val]) => (
          <div key={label} className={S.statBox}>
            <dt className="truncate text-[11px] text-[var(--naro-text-muted)]">{label}</dt>
            <dd className="m-0 truncate text-xs font-semibold tabular-nums text-[var(--naro-text)] sm:text-sm">
              {val}
            </dd>
          </div>
        ))}
      </dl>
    </Link>
  )
}

function LeaderboardsSkeleton({ isCreators }: { isCreators: boolean }) {
  const skel = (h: string) => cn('w-full rounded-2xl border border-white/[0.06]', h)
  return (
    <section aria-label={isCreators ? '创作者排行榜加载中' : '角色排行榜加载中'} className="flex flex-col gap-4">
      <div className={cn('grid grid-cols-1 gap-4', isCreators ? 'md:grid-cols-3' : 'sm:grid-cols-3')}>
        {SKEL_TOP.map((k) => (
          <Skeleton key={k} className={skel(isCreators ? 'h-44' : 'aspect-[3/4]')} />
        ))}
      </div>
      <div className={isCreators ? 'grid grid-cols-1 gap-3 xl:grid-cols-2' : MARKET_POSTER_GRID_CLASS}>
        {SKEL_REST.map((k) => (
          <Skeleton key={k} className={skel(isCreators ? 'h-36' : 'aspect-[3/4]')} />
        ))}
      </div>
    </section>
  )
}

/**
 * 叙梦 Naro 社区风云榜主页面（`/leaderboards`）。
 * 支持总榜 / 月榜 / 周榜时间维度切换，以及角色热度榜、角色畅聊榜、创作者影响力榜三榜聚合浏览。
 */
export function LeaderboardsPage() {
  const navigate = useNavigate()
  const [period, setPeriod] = useState<Period>('all')
  const [activeTab, setActiveTab] = useState<TabId>('hot')

  const query = useQuery({
    queryKey: queryKeys.leaderboards(period),
    queryFn: ({ signal }) => fetchCommunityLeaderboards({ period, limit: LIMIT }, signal),
    placeholderData: keepPreviousData,
    staleTime: 60_000,
  })

  const hotList = query.data?.hot_characters ?? []
  const chatList = query.data?.chat_characters ?? []
  const creators = query.data?.top_creators ?? []
  const activeChars = activeTab === 'chat' ? chatList : hotList
  const counts: Record<TabId, number> = { hot: hotList.length, chat: chatList.length, creators: creators.length }
  const activeMeta = TABS.find((t) => t.id === activeTab) ?? TABS[0]!
  const isEmpty = activeTab === 'creators' ? creators.length === 0 : activeChars.length === 0
  const renderChar = (item: ApiSchema<'CharacterListItem'>, rank: number) => (
    <RankedCharacterCard
      key={item.id}
      item={item}
      rank={rank}
      mode={activeTab === 'chat' ? 'chat' : 'hot'}
      onNavigate={navigate}
    />
  )

  return (
    <div className="mx-auto flex w-full max-w-[1600px] flex-col gap-5">
      <SurfaceCard className="naro-ambient-aura flex flex-col gap-4 p-5 sm:p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div className="flex min-w-0 flex-col gap-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="amber" className="gap-1">
                <Trophy className="h-3 w-3" aria-hidden="true" />
                社区实时聚合
              </Badge>
              {query.data?.generated_at ? (
                <span className="text-[11px] tabular-nums text-[var(--naro-text-muted)]">
                  更新于 {formatDateTime(query.data.generated_at)}
                </span>
              ) : null}
            </div>
            <h1 className="m-0 text-xl font-semibold tracking-tight text-[var(--naro-text)] sm:text-2xl">
              叙梦 Naro · 社区风云榜
            </h1>
            <p className="m-0 text-xs text-[var(--naro-text-secondary)] sm:text-sm">
              追踪全站最受欢迎的角色卡、高频畅聊作品与高影响力创作者。
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <div role="group" aria-label="榜单时间维度" className={S.periodGroup}>
              {PERIODS.map((opt) => (
                <Button
                  key={opt.value}
                  variant="subtle"
                  size="sm"
                  aria-pressed={period === opt.value}
                  onClick={() => setPeriod(opt.value)}
                  className={cn('h-7 rounded-lg px-3 text-xs', period === opt.value && MARKET_PILL_STYLES.sortActive)}
                >
                  {opt.label}
                </Button>
              ))}
            </div>
            <Link to="/tags" className={S.tagsLink}>
              <Tag className="h-3.5 w-3.5" aria-hidden="true" />
              <span>题材标签专题</span>
            </Link>
          </div>
        </div>
        <div className="flex flex-col gap-2 border-t border-white/[0.08] pt-4 sm:flex-row sm:items-center sm:justify-between">
          <div role="tablist" aria-label="排行榜单分类" className="flex flex-wrap items-center gap-2">
            {TABS.map(({ id, label, icon: Icon }) => {
              const selected = activeTab === id
              return (
                <Button
                  key={id}
                  role="tab"
                  aria-selected={selected}
                  variant={selected ? 'amber' : 'ghost'}
                  size="sm"
                  onClick={() => setActiveTab(id)}
                  className="h-8 rounded-full px-3.5 text-xs"
                >
                  <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{label}</span>
                  {query.data ? (
                    <span
                      className={cn(
                        S.tabCount,
                        selected ? 'bg-black/20 text-[#09090b]' : 'bg-white/[0.07] text-[var(--naro-text-muted)]',
                      )}
                    >
                      {counts[id]}
                    </span>
                  ) : null}
                </Button>
              )
            })}
          </div>
          <p className="m-0 text-xs text-[var(--naro-text-muted)]">{activeMeta.desc}</p>
        </div>
      </SurfaceCard>

      {query.isPending ? (
        <LeaderboardsSkeleton isCreators={activeTab === 'creators'} />
      ) : query.isError ? (
        <section role="alert" className={MARKET_LAYOUT_STYLES.errorPanel}>
          <AlertTriangle className="h-7 w-7 text-[var(--naro-danger)]" aria-hidden="true" />
          <h2 className="m-0 text-sm font-semibold text-[var(--naro-text)]">加载社区风云榜失败</h2>
          <p className="m-0 max-w-md text-xs text-red-200/90">
            {extractErrorMessage(query.error, '榜单服务暂不可用，请稍后重试')}
          </p>
          <Button variant="primary" size="sm" loading={query.isFetching} onClick={() => void query.refetch()}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            重试
          </Button>
        </section>
      ) : isEmpty ? (
        <EmptyState
          icon={<Compass className="h-5 w-5" aria-hidden="true" />}
          title={activeTab === 'creators' ? '当前时间维度暂无上榜创作者' : '当前时间维度暂无上榜角色'}
          description="切换至总榜查看全站累计热度，或前往角色广场发现更多公开角色卡。"
          action={
            <>
              {period !== 'all' ? (
                <Button variant="ghost" size="sm" onClick={() => setPeriod('all')}>
                  查看总榜
                </Button>
              ) : null}
              <Button variant="primary" size="sm" onClick={() => navigate('/')}>
                前往角色广场
              </Button>
            </>
          }
        />
      ) : activeTab === 'creators' ? (
        <section
          role="tabpanel"
          aria-label="创作者影响力榜"
          className={cn('flex flex-col gap-4 transition-opacity', query.isFetching && 'opacity-75')}
        >
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {creators.slice(0, 3).map((c, i) => (
              <CreatorLeaderboardCard key={c.user_id} creator={c} rank={i + 1} featured />
            ))}
          </div>
          {creators.length > 3 ? (
            <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
              {creators.slice(3).map((c, i) => (
                <CreatorLeaderboardCard key={c.user_id} creator={c} rank={i + 4} featured={false} />
              ))}
            </div>
          ) : null}
        </section>
      ) : (
        <section
          role="tabpanel"
          aria-label={activeMeta.label}
          className={cn('flex flex-col gap-5 transition-opacity', query.isFetching && 'opacity-75')}
        >
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            {activeChars.slice(0, 3).map((item, i) => renderChar(item, i + 1))}
          </div>
          {activeChars.length > 3 ? (
            <div className={MARKET_POSTER_GRID_CLASS}>
              {activeChars.slice(3).map((item, i) => renderChar(item, i + 4))}
            </div>
          ) : null}
        </section>
      )}
    </div>
  )
}
