import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import {
  ArrowLeft,
  CalendarDays,
  Coins,
  Compass,
  Flame,
  Heart,
  Layers,
  MessageSquare,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Trophy,
  UserCheck,
  UserPlus,
  Users,
  Zap,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton, SurfaceCard } from '@/components/primitives/Card'
import { CharacterPosterCard } from '@/features/market/CharacterPosterCard'
import { toggleFollowCreator } from '@/services/characterApi'
import { createChatSession } from '@/services/chatSessionApi'
import { fetchCreatorPublicProfile } from '@/services/communityApi'
import { ApiBusinessError, extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { useAuthStore } from '@/stores/authStore'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'
import { formatCompactNumber, formatDateTime } from '@/utils/sanitize'

type SortKey = 'hot' | 'latest'
type CreatorProfile = ApiSchema<'CreatorPublicProfileData'>
type CharacterItem = ApiSchema<'CharacterListItem'>

const POSTER_GRID = 'grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-5'
const STAT_GRID = 'grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5'
const BANNER_CLS =
  'relative flex h-28 items-start justify-end overflow-hidden border-b border-white/[0.06] bg-[radial-gradient(circle_at_18%_22%,rgba(245,158,11,0.28),transparent_56%),radial-gradient(circle_at_84%_78%,rgba(251,191,36,0.14),transparent_52%),linear-gradient(135deg,#2b1f12,#15131a,#0b0b0f)] p-4 sm:h-36 sm:p-5'
const FOLLOW_ON =
  'border-amber-400/40 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)] hover:bg-amber-500/20'

function isNotFoundError(error: unknown): boolean {
  return error instanceof ApiBusinessError
    ? error.status === 404 || error.code === 404
    : axios.isAxiosError(error) && error.response?.status === 404
}

function sortCharacters(items: ReadonlyArray<CharacterItem>, sortBy: SortKey): CharacterItem[] {
  const toTs = (iso: string | null | undefined) => (iso && Number.isFinite(Date.parse(iso)) ? Date.parse(iso) : 0)
  return [...items].sort((a, b) => {
    const hot = Number(b.metrics?.hot_score ?? 0) - Number(a.metrics?.hot_score ?? 0)
    const time = toTs(b.published_at ?? b.created_at) - toTs(a.published_at ?? a.created_at)
    return sortBy === 'latest' ? time || hot : hot || time
  })
}

function CreatorProfileSkeleton() {
  return (
    <section className="flex flex-col gap-6" aria-busy="true" aria-label="创作者主页加载中">
      <SurfaceCard padded={false} className="overflow-hidden">
        <Skeleton className="h-28 w-full rounded-none sm:h-36" />
        <div className="flex flex-col gap-4 p-5 sm:p-6">
          <div className="-mt-12 flex items-end justify-between gap-4 sm:-mt-14">
            <Skeleton className="h-20 w-20 rounded-2xl sm:h-24 sm:w-24" />
            <Skeleton className="h-10 w-28 rounded-xl" />
          </div>
          <Skeleton className="h-9 w-full max-w-2xl" />
          <div className={STAT_GRID}>
            {(['f', 'w', 'c', 'm', 't'] as const).map((k) => (
              <Skeleton key={k} className="h-16 w-full last:col-span-2 sm:last:col-span-1" />
            ))}
          </div>
        </div>
      </SurfaceCard>
      <div className={POSTER_GRID}>
        {(['1', '2', '3', '4', '5', '6', '7', '8'] as const).map((k) => (
          <Skeleton key={k} className="aspect-[3/4] w-full rounded-2xl border border-white/[0.06]" />
        ))}
      </div>
    </section>
  )
}

/**
 * 创作者公开主页（`/creators/:creatorId`）。
 * 呈现暗夜暖金创作者 Hero 档案卡、关注互动与本人创作工坊直达、核心统计指标概览条，
 * 以及支持热门/最新本地排序、标签联动广场筛选与一键悬停开聊的 3:4 公开作品海报墙。
 */
export function CreatorProfilePage() {
  const { creatorId = '' } = useParams<{ creatorId: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const user = useAuthStore((s) => s.user)
  const openAuthModal = useAuthStore((s) => s.openAuthModal)
  const [sortBy, setSortBy] = useState<SortKey>('hot')
  const [sortStatus, setSortStatus] = useState('')
  const [failedAvatarUrl, setFailedAvatarUrl] = useState<string | null>(null)
  const [quickChattingId, setQuickChattingId] = useState<string | null>(null)
  const profileKey = queryKeys.creatorProfile(creatorId)
  const profileQuery = useQuery({
    queryKey: profileKey,
    queryFn: ({ signal }) => fetchCreatorPublicProfile(creatorId, signal),
    enabled: Boolean(creatorId),
  })
  const profile = profileQuery.data
  const sortedCharacters = useMemo(() => sortCharacters(profile?.characters ?? [], sortBy), [profile, sortBy])
  const patchProfile = (updater: (prev: CreatorProfile) => CreatorProfile) =>
    queryClient.setQueryData<CreatorProfile>(profileKey, (prev) => (prev ? updater(prev) : prev))

  const followMutation = useMutation({
    mutationFn: (targetCreatorId: string) => toggleFollowCreator(targetCreatorId),
    onMutate: async () => {
      await queryClient.cancelQueries({ queryKey: profileKey })
      const previous = queryClient.getQueryData<CreatorProfile>(profileKey)
      patchProfile((prev) => ({
        ...prev,
        is_following: !prev.is_following,
        follower_count: Math.max(0, (prev.follower_count ?? 0) + (prev.is_following ? -1 : 1)),
      }))
      return { previous }
    },
    onSuccess: (data) => {
      patchProfile((prev) => ({ ...prev, is_following: data.is_following, follower_count: data.follower_count }))
      toast.success(data.is_following ? `已关注创作者 ${profile?.username ?? ''}` : '已取消关注')
      void queryClient.invalidateQueries({ queryKey: queryKeys.leaderboards() })
    },
    onError: (err, _id, ctx) => {
      if (ctx?.previous) queryClient.setQueryData(profileKey, ctx.previous)
      toast.error(extractErrorMessage(err, '关注操作失败，请稍后重试'))
    },
  })

  const handleFollowClick = () => {
    if (!profile) return
    return user ? followMutation.mutate(profile.user_id) : openAuthModal('login')
  }

  const handleQuickChat = async (item: CharacterItem) => {
    if (!user) {
      toast.info('请先登录后即可与角色开启对话')
      return openAuthModal('login')
    }
    if (quickChattingId) return
    setQuickChattingId(item.id)
    try {
      const session = await createChatSession({ character_id: item.id })
      void navigate(`/chat/${session.id}`)
    } catch (err) {
      toast.error(extractErrorMessage(err, '创建对话会话失败，请稍后重试'))
    } finally {
      setQuickChattingId(null)
    }
  }

  const isSelf = Boolean(user && profile && user.user_id === profile.user_id)
  const isFollowing = Boolean(profile?.is_following)
  const avatarUrl = profile?.avatar_url?.trim() ?? ''
  const showAvatar = Boolean(avatarUrl) && failedAvatarUrl !== avatarUrl
  const monogram = (profile?.username.trim().slice(0, 1) || '梦').toUpperCase()
  const FollowIcon = isFollowing ? UserCheck : UserPlus
  const notFound = profileQuery.isError && isNotFoundError(profileQuery.error)
  const errTitle = !creatorId ? '未指定创作者标识' : notFound ? '创作者不存在或已注销' : '创作者主页加载失败'
  const errDesc = !creatorId
    ? '请从角色广场或创作者排行榜选择一位创作者进入公开主页。'
    : extractErrorMessage(profileQuery.error, '暂时无法读取该创作者公开档案，请稍后重试。')
  const emptyDesc = isSelf
    ? '前往创作工坊发布你的第一张角色卡，让更多玩家探索你的世界观。'
    : '该创作者暂未公开发布角色卡，点击关注即可随时追踪新作上架。'
  const stats = profile
    ? ([
        ['真实粉丝', formatCompactNumber(profile.follower_count ?? 0), Users, false],
        ['公开作品', formatCompactNumber(profile.character_count ?? sortedCharacters.length), Layers, false],
        ['累计对话', formatCompactNumber(profile.total_chats ?? 0), MessageSquare, false],
        ['累计消息轮次', formatCompactNumber(profile.total_messages ?? 0), Zap, false],
        ['累计获赏', formatCompactNumber(profile.total_tips ?? 0), Coins, true],
      ] as const)
    : []

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <Button variant="ghost" size="sm" onClick={() => void navigate('/')}>
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          返回角色广场
        </Button>
        <Button variant="ghost" size="sm" onClick={() => void navigate('/leaderboards')}>
          <Trophy className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
          查看排行榜
        </Button>
      </div>

      {profileQuery.isPending && creatorId ? (
        <CreatorProfileSkeleton />
      ) : !creatorId || profileQuery.isError || !profile ? (
        <SurfaceCard>
          <EmptyState
            icon={<ShieldAlert className="h-5 w-5" aria-hidden="true" />}
            title={errTitle}
            description={errDesc}
            action={
              <>
                <Button variant="primary" onClick={() => void navigate('/')}>
                  返回角色广场
                </Button>
                {creatorId && !notFound ? (
                  <Button variant="ghost" loading={profileQuery.isFetching} onClick={() => void profileQuery.refetch()}>
                    <RefreshCw className="h-4 w-4" aria-hidden="true" />
                    重新加载
                  </Button>
                ) : null}
              </>
            }
          />
        </SurfaceCard>
      ) : (
        <>
          <SurfaceCard padded={false} className="overflow-hidden">
            <div className={BANNER_CLS}>
              <Badge tone="amber" className="border-amber-400/35 bg-black/45 backdrop-blur-md">
                <Sparkles className="h-3 w-3" aria-hidden="true" />
                创作者频道
              </Badge>
            </div>

            <div className="flex flex-col gap-5 p-5 sm:p-6">
              <div className="-mt-12 flex flex-col gap-4 sm:-mt-16 sm:flex-row sm:items-end sm:justify-between">
                <div className="flex min-w-0 items-end gap-4">
                  <div className="flex h-20 w-20 shrink-0 items-center justify-center overflow-hidden rounded-2xl border-2 border-[#121216] bg-[#1e1711] shadow-xl ring-1 ring-amber-400/35 sm:h-24 sm:w-24">
                    {showAvatar ? (
                      <img
                        src={avatarUrl}
                        alt={`${profile.username} 头像`}
                        onError={() => setFailedAvatarUrl(avatarUrl)}
                        className="h-full w-full object-cover"
                      />
                    ) : (
                      <span aria-hidden="true" className="font-serif text-3xl font-semibold text-amber-300 sm:text-4xl">
                        {monogram}
                      </span>
                    )}
                  </div>
                  <div className="flex min-w-0 flex-col gap-1.5 pb-0.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <h1 className="m-0 truncate text-xl font-bold tracking-tight text-[var(--naro-text)] sm:text-2xl">
                        {profile.username}
                      </h1>
                      <Badge tone="amber">C{profile.creator_level ?? 1}</Badge>
                      <Badge tone="neutral">Lv.{profile.player_level ?? 1}</Badge>
                    </div>
                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs tabular-nums text-[var(--naro-text-muted)]">
                      <span className="inline-flex items-center gap-1.5">
                        <CalendarDays className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        加入于 {formatDateTime(profile.joined_at).split(' ')[0]}
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <Heart className="h-3.5 w-3.5 shrink-0 text-rose-400/80" aria-hidden="true" />
                        累计获赞 {formatCompactNumber(profile.total_likes ?? 0)}
                      </span>
                    </div>
                  </div>
                </div>

                {isSelf ? (
                  <Button variant="primary" onClick={() => void navigate('/studio')} className="w-fit shrink-0">
                    <Sparkles className="h-4 w-4" aria-hidden="true" />
                    进入创作工坊
                  </Button>
                ) : (
                  <Button
                    variant={isFollowing ? 'ghost' : 'primary'}
                    aria-pressed={isFollowing}
                    loading={followMutation.isPending}
                    onClick={handleFollowClick}
                    className={cn('w-fit min-w-28 shrink-0', isFollowing && FOLLOW_ON)}
                  >
                    <FollowIcon className="h-4 w-4" aria-hidden="true" />
                    {isFollowing ? '已关注' : '关注'}
                  </Button>
                )}
              </div>

              <p className="m-0 max-w-3xl whitespace-pre-wrap break-words text-sm leading-relaxed text-[var(--naro-text-secondary)]">
                {profile.bio?.trim() || '这位创作者暂未填写个人简介，欢迎浏览下方公开作品开启沉浸式叙事。'}
              </p>

              <section aria-label="创作者核心统计" className={STAT_GRID}>
                {stats.map(([label, value, Icon, amber]) => {
                  const tone = amber ? 'text-[var(--naro-amber-bright)]' : 'text-[var(--naro-text)]'
                  return (
                    <div
                      key={label}
                      className="flex flex-col gap-1 rounded-xl border border-white/[0.07] bg-white/[0.02] px-3.5 py-3 last:col-span-2 sm:last:col-span-1"
                    >
                      <span className="inline-flex items-center gap-1.5 text-xs text-[var(--naro-text-muted)]">
                        <Icon className={cn('h-3.5 w-3.5', amber && tone)} aria-hidden="true" />
                        {label}
                      </span>
                      <span className={cn('text-lg font-bold tabular-nums', tone)}>{value}</span>
                    </div>
                  )
                })}
              </section>
            </div>
          </SurfaceCard>

          <section aria-label="创作者公开作品" className="flex flex-col gap-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <Flame className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                <h2 className="m-0 text-base font-semibold text-[var(--naro-text)]">公开作品</h2>
                <Badge tone="neutral">{sortedCharacters.length}</Badge>
              </div>
              {sortedCharacters.length > 1 ? (
                <div
                  role="group"
                  aria-label="作品排序方式"
                  className="inline-flex gap-1 rounded-xl border border-white/[0.08] bg-white/[0.02] p-1"
                >
                  {(['hot', 'latest'] as const).map((v) => (
                    <Button
                      key={v}
                      variant="subtle"
                      size="sm"
                      aria-pressed={sortBy === v}
                      onClick={() => {
                        setSortBy(v)
                        setSortStatus(`已按${v === 'hot' ? '热门' : '最新'}排序，共 ${sortedCharacters.length} 件`)
                      }}
                      className={cn('h-7 rounded-lg px-3 text-xs', sortBy === v && 'bg-white/[0.12] font-semibold')}
                    >
                      {v === 'hot' ? '热门' : '最新'}
                    </Button>
                  ))}
                </div>
              ) : null}
            </div>
            <p role="status" className="sr-only">
              {sortStatus}
            </p>
            {sortedCharacters.length === 0 ? (
              <EmptyState
                icon={<Compass className="h-5 w-5" aria-hidden="true" />}
                title="暂无公开角色作品"
                description={emptyDesc}
                action={
                  <Button
                    variant={isSelf ? 'primary' : 'ghost'}
                    size="sm"
                    onClick={() => void navigate(isSelf ? '/studio' : '/')}
                  >
                    {isSelf ? '进入创作工坊' : '返回角色广场'}
                  </Button>
                }
              />
            ) : (
              <div className={POSTER_GRID}>
                {sortedCharacters.map((item) => (
                  <CharacterPosterCard
                    key={item.id}
                    item={item}
                    quickChatPending={quickChattingId === item.id}
                    onTagClick={(tag) => void navigate(`/?tag=${encodeURIComponent(tag)}`)}
                    onQuickChat={(target) => void handleQuickChat(target)}
                  />
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </div>
  )
}
