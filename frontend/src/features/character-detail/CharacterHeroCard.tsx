import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  Bookmark,
  Coins,
  FileJson,
  Gift,
  Heart,
  ImageDown,
  MessageSquare,
  Share2,
  ShieldAlert,
  Sparkles,
  Star,
  UserCheck,
  UserPlus,
  Users,
} from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { Badge, type BadgeTone, SurfaceCard } from '@/components/primitives/Card'
import { TipCreatorDialog } from '@/features/character-detail/TipCreatorDialog'
import {
  exportCharacterCardFile,
  rateCharacter,
  toggleCharacterFavorite,
  toggleCharacterLike,
  toggleFollowCreator,
} from '@/services/characterApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { useAuthStore } from '@/stores/authStore'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'
import { formatCompactNumber } from '@/utils/sanitize'

const STAR_LEVELS: readonly number[] = [1, 2, 3, 4, 5]
const EXPORT_ACTIONS = [
  { format: 'png', label: '导出 PNG (V3)', Icon: ImageDown },
  { format: 'json', label: '导出 JSON (V3)', Icon: FileJson },
] as const

const STATUS_META: Record<ApiSchema<'CharacterStatus'>, { label: string; tone: BadgeTone }> = {
  published: { label: '已上架', tone: 'success' },
  draft: { label: '草稿', tone: 'neutral' },
  private: { label: '仅自己可见', tone: 'outline' },
  banned: { label: '已下架', tone: 'danger' },
  deleted: { label: '已删除', tone: 'danger' },
}

export interface CharacterHeroCardProps {
  character: ApiSchema<'CharacterDetailData'>
  startingChat: boolean
  onStartChat: () => void
}

/**
 * 角色详情页左侧英雄海报卡。
 * 展示 3:4 封面海报与 18+ 分级标记、纯白主 CTA、点赞/收藏/1-5 星评分、
 * 真实创作者粉丝卡、打赏联动失效、分享链接复制与 SillyTavern V3 导出。
 */
export function CharacterHeroCard({ character, startingChat, onStartChat }: CharacterHeroCardProps) {
  const queryClient = useQueryClient()
  const user = useAuthStore((s) => s.user)
  const openAuthModal = useAuthStore((s) => s.openAuthModal)
  const [hoverStar, setHoverStar] = useState<number | null>(null)
  const [tipOpen, setTipOpen] = useState(false)
  const [exportingFormat, setExportingFormat] = useState<'png' | 'json' | null>(null)

  const detailKey = queryKeys.character(character.id)
  const isSelfCreator = Boolean(user && user.user_id === character.creator.user_id)
  const isLiked = Boolean(character.is_liked)
  const isFavorited = Boolean(character.is_favorited)
  const isFollowing = Boolean(character.is_following_creator)
  const userRating = character.rating ?? 0
  const displayedStar = hoverStar ?? userRating
  const statusInfo = STATUS_META[character.status]
  const FollowIcon = isFollowing ? UserCheck : UserPlus

  const requireAuth = (): boolean => {
    if (user) return true
    openAuthModal('login')
    return false
  }

  const patchDetail = (updater: (prev: ApiSchema<'CharacterDetailData'>) => ApiSchema<'CharacterDetailData'>) => {
    queryClient.setQueryData<ApiSchema<'CharacterDetailData'>>(detailKey, (prev) => (prev ? updater(prev) : prev))
  }

  const runOptimisticToggle = async (
    flagKey: 'is_liked' | 'is_favorited',
    countKey: 'like_count' | 'favorite_count',
  ) => {
    await queryClient.cancelQueries({ queryKey: detailKey })
    const previous = queryClient.getQueryData<ApiSchema<'CharacterDetailData'>>(detailKey)
    if (previous) {
      const nextFlag = !previous[flagKey]
      queryClient.setQueryData(detailKey, {
        ...previous,
        [flagKey]: nextFlag,
        metrics: {
          ...previous.metrics,
          [countKey]: Math.max(0, (previous.metrics[countKey] ?? 0) + (nextFlag ? 1 : -1)),
        },
      })
    }
    return { previous }
  }

  const likeMutation = useMutation({
    mutationFn: () => toggleCharacterLike(character.id),
    onMutate: () => runOptimisticToggle('is_liked', 'like_count'),
    onSuccess: (data) => {
      patchDetail((prev) => ({
        ...prev,
        is_liked: data.is_liked,
        metrics: { ...prev.metrics, like_count: data.like_count, hot_score: data.hot_score },
      }))
      void queryClient.invalidateQueries({ queryKey: detailKey })
    },
    onError: (err, _vars, ctx) => {
      if (ctx?.previous) queryClient.setQueryData(detailKey, ctx.previous)
      toast.error(extractErrorMessage(err, '点赞操作失败，请稍后重试'))
    },
  })

  const favoriteMutation = useMutation({
    mutationFn: () => toggleCharacterFavorite(character.id),
    onMutate: () => runOptimisticToggle('is_favorited', 'favorite_count'),
    onSuccess: (data) => {
      patchDetail((prev) => ({
        ...prev,
        is_favorited: data.is_favorited,
        metrics: { ...prev.metrics, favorite_count: data.favorite_count, hot_score: data.hot_score },
      }))
      toast.success(data.is_favorited ? '已加入收藏夹' : '已取消收藏')
      void queryClient.invalidateQueries({ queryKey: detailKey })
    },
    onError: (err, _vars, ctx) => {
      if (ctx?.previous) queryClient.setQueryData(detailKey, ctx.previous)
      toast.error(extractErrorMessage(err, '收藏操作失败，请稍后重试'))
    },
  })

  const rateMutation = useMutation({
    mutationFn: (rating: number) => rateCharacter(character.id, { rating }),
    onSuccess: (data) => {
      patchDetail((prev) => ({
        ...prev,
        rating: data.rating,
        metrics: {
          ...prev.metrics,
          average_rating: data.average_rating,
          rating_count: data.rating_count,
          rating_sum: data.rating_sum,
          hot_score: data.hot_score,
        },
      }))
      toast.success(`已为该角色评定 ${data.rating} 星`)
      void queryClient.invalidateQueries({ queryKey: detailKey })
    },
    onError: (err) => toast.error(extractErrorMessage(err, '评分提交失败，请稍后重试')),
  })

  const followMutation = useMutation({
    mutationFn: () => toggleFollowCreator(character.creator.user_id),
    onSuccess: (data) => {
      patchDetail((prev) => ({
        ...prev,
        is_following_creator: data.is_following,
        creator: { ...prev.creator, follower_count: data.follower_count },
      }))
      toast.success(data.is_following ? `已关注创作者 ${character.creator.username}` : '已取消关注')
      void queryClient.invalidateQueries({ queryKey: detailKey })
    },
    onError: (err) => toast.error(extractErrorMessage(err, '关注操作失败，请稍后重试')),
  })

  const handleExport = async (format: 'png' | 'json') => {
    setExportingFormat(format)
    try {
      await exportCharacterCardFile(character.id, character.name, { format, spec: 'v3' })
      toast.success(`已导出 SillyTavern V3 ${format.toUpperCase()} 角色卡`)
    } catch (err) {
      toast.error(extractErrorMessage(err, '角色卡导出失败，请稍后重试'))
    } finally {
      setExportingFormat(null)
    }
  }

  const handleCopyShareLink = async () => {
    try {
      if (!navigator.clipboard?.writeText) throw new Error('clipboard_unavailable')
      await navigator.clipboard.writeText(`${window.location.origin}/characters/${character.id}`)
      toast.success('分享链接已复制到剪贴板')
    } catch {
      toast.error('复制分享链接失败，请手动复制地址栏链接')
    }
  }

  const summaryStats = [
    ['累计对话', formatCompactNumber(character.metrics.chat_count), false],
    ['浏览热度', formatCompactNumber(character.metrics.view_count), false],
    ['累计获赏', formatCompactNumber(character.metrics.tip_total_coins), true],
  ] as const

  return (
    <div className="flex flex-col gap-4">
      <SurfaceCard padded={false} className="overflow-hidden">
        <div className="relative aspect-[3/4] w-full overflow-hidden bg-[#15151c]">
          {character.avatar_url ? (
            <img src={character.avatar_url} alt={character.name} className="h-full w-full object-cover" />
          ) : (
            <div className="flex h-full w-full flex-col items-center justify-center gap-3 bg-gradient-to-br from-[#1b1922] via-[#121216] to-[#1a1510]">
              <div className="flex h-16 w-16 items-center justify-center rounded-2xl border border-amber-400/25 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]">
                <Sparkles className="h-7 w-7" aria-hidden="true" />
              </div>
              <span className="text-2xl font-semibold tracking-wide text-[var(--naro-text-secondary)]">
                {character.name.slice(0, 1)}
              </span>
            </div>
          )}

          <div className="pointer-events-none absolute inset-x-0 top-0 flex items-start justify-between gap-2 p-3.5">
            <Badge tone={statusInfo.tone}>{statusInfo.label}</Badge>
            {character.is_nsfw ? (
              <Badge
                tone="danger"
                className="border-red-400/60 bg-red-500/25 font-semibold text-red-100 shadow-sm backdrop-blur-sm"
              >
                <ShieldAlert className="h-3 w-3" aria-hidden="true" />
                18+ 分级
              </Badge>
            ) : (
              <Badge tone="neutral">全年龄</Badge>
            )}
          </div>

          <div className="absolute inset-x-0 bottom-0 flex flex-col gap-1.5 bg-gradient-to-t from-[#09090b] via-[#09090b]/85 to-transparent px-4 pt-16 pb-4">
            <h1 className="m-0 text-xl font-semibold tracking-tight text-[var(--naro-text)]">{character.name}</h1>
            {character.tagline ? (
              <p className="m-0 line-clamp-2 text-xs leading-relaxed text-[var(--naro-text-secondary)]">
                {character.tagline}
              </p>
            ) : null}
          </div>
        </div>

        <div className="flex flex-col gap-3.5 p-4">
          <div className="grid grid-cols-3 gap-2 rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2.5 text-center">
            {summaryStats.map(([label, value, amber], idx) => (
              <div key={label} className={cn('flex flex-col gap-0.5', idx === 1 && 'border-x border-white/[0.06]')}>
                <span
                  className={cn(
                    'inline-flex items-center justify-center gap-1 text-xs font-semibold tabular-nums',
                    amber ? 'text-[var(--naro-amber-bright)]' : 'text-[var(--naro-text)]',
                  )}
                >
                  {amber ? <Coins className="h-3 w-3" aria-hidden="true" /> : null}
                  {value}
                </span>
                <span className="text-[11px] text-[var(--naro-text-muted)]">{label}</span>
              </div>
            ))}
          </div>

          <Button variant="primary" size="lg" loading={startingChat} onClick={onStartChat} className="w-full">
            <MessageSquare className="h-4 w-4" aria-hidden="true" />
            开始对话
          </Button>

          <div className="grid grid-cols-2 gap-2">
            <Button
              variant="ghost"
              size="md"
              aria-pressed={isLiked}
              loading={likeMutation.isPending}
              onClick={() => requireAuth() && likeMutation.mutate()}
              className={cn(
                'w-full tabular-nums',
                isLiked && 'border-rose-400/35 bg-rose-500/15 text-rose-200 hover:bg-rose-500/20',
              )}
            >
              <Heart className={cn('h-4 w-4', isLiked && 'fill-rose-400 text-rose-400')} aria-hidden="true" />
              <span>{isLiked ? '已赞' : '点赞'}</span>
              <span className="text-xs opacity-90">{formatCompactNumber(character.metrics.like_count)}</span>
            </Button>

            <Button
              variant="ghost"
              size="md"
              aria-pressed={isFavorited}
              loading={favoriteMutation.isPending}
              onClick={() => requireAuth() && favoriteMutation.mutate()}
              className={cn(
                'w-full tabular-nums',
                isFavorited &&
                  'border-amber-400/40 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)] hover:bg-amber-500/20',
              )}
            >
              <Bookmark className={cn('h-4 w-4', isFavorited && 'fill-amber-400 text-amber-400')} aria-hidden="true" />
              <span>{isFavorited ? '已藏' : '收藏'}</span>
              <span className="text-xs opacity-90">{formatCompactNumber(character.metrics.favorite_count)}</span>
            </Button>
          </div>

          <div className="flex flex-col gap-2 rounded-xl border border-white/[0.07] bg-white/[0.02] p-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-[var(--naro-text-secondary)]">社区评分</span>
              <span className="text-xs tabular-nums text-[var(--naro-text)]">
                <strong className="font-semibold text-[var(--naro-amber-bright)]">
                  {(character.metrics.average_rating ?? 0).toFixed(1)}
                </strong>
                <span className="ml-1 text-[var(--naro-text-muted)]">
                  ({character.metrics.rating_count ?? 0} 人评分)
                </span>
              </span>
            </div>

            <div className="flex items-center justify-between gap-1" onMouseLeave={() => setHoverStar(null)}>
              <div className="flex items-center gap-0.5" role="group" aria-label="角色星级评分">
                {STAR_LEVELS.map((star) => (
                  <Button
                    key={star}
                    variant="subtle"
                    size="icon"
                    aria-label={`评 ${star} 星`}
                    aria-pressed={userRating === star}
                    disabled={rateMutation.isPending}
                    onMouseEnter={() => setHoverStar(star)}
                    onClick={() => requireAuth() && rateMutation.mutate(star)}
                    className="h-8 w-8 rounded-lg"
                  >
                    <Star
                      className={cn(
                        'h-4 w-4 transition-colors',
                        star <= displayedStar ? 'fill-amber-400 text-amber-400' : 'text-[var(--naro-text-muted)]',
                      )}
                      aria-hidden="true"
                    />
                  </Button>
                ))}
              </div>
              <span className="text-[11px] tabular-nums text-[var(--naro-text-muted)]">
                {userRating > 0 ? `已评 ${userRating} 星` : '点击打分'}
              </span>
            </div>
          </div>
        </div>
      </SurfaceCard>

      <SurfaceCard className="flex flex-col gap-3.5 p-4">
        <Link
          to={`/creators/${character.creator.user_id}`}
          className="group flex items-center gap-3 rounded-xl no-underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400/60"
        >
          {character.creator.avatar_url ? (
            <img
              src={character.creator.avatar_url}
              alt={character.creator.username}
              className="h-10 w-10 shrink-0 rounded-full border border-white/[0.12] object-cover transition-transform group-hover:scale-105"
            />
          ) : (
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-amber-400/25 bg-[var(--naro-amber-soft)] text-sm font-semibold text-[var(--naro-amber-bright)]">
              {character.creator.username.slice(0, 1).toUpperCase()}
            </div>
          )}
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <div className="flex items-center gap-1.5">
              <span className="truncate text-sm font-semibold text-[var(--naro-text)] transition-colors group-hover:text-[var(--naro-amber-bright)]">
                {character.creator.username}
              </span>
              <Badge tone="amber">Lv.{character.creator.creator_level ?? 1}</Badge>
            </div>
            <div className="flex items-center gap-1.5 text-xs text-[var(--naro-text-muted)]">
              <span className="inline-flex items-center gap-1 tabular-nums">
                <Users className="h-3.5 w-3.5" aria-hidden="true" />
                {formatCompactNumber(character.creator.follower_count ?? 0)} 位粉丝
              </span>
              <span className="text-[var(--naro-amber-bright)]/80">· 查看主页</span>
            </div>
          </div>
        </Link>

        {isSelfCreator ? (
          <div className="rounded-xl border border-white/[0.08] bg-white/[0.02] px-3 py-2 text-center text-xs text-[var(--naro-text-muted)]">
            你是该角色的创作者
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-2">
            <Button
              variant="ghost"
              size="sm"
              aria-pressed={isFollowing}
              loading={followMutation.isPending}
              onClick={() => requireAuth() && followMutation.mutate()}
              className={cn(
                'h-9 w-full',
                isFollowing && 'border-amber-400/35 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
              )}
            >
              <FollowIcon className="h-3.5 w-3.5" aria-hidden="true" />
              {isFollowing ? '已关注' : '关注'}
            </Button>
            <Button variant="amber" size="sm" onClick={() => requireAuth() && setTipOpen(true)} className="h-9 w-full">
              <Gift className="h-3.5 w-3.5" aria-hidden="true" />
              打赏支持
            </Button>
          </div>
        )}
      </SurfaceCard>

      <SurfaceCard className="flex flex-col gap-2.5 p-4">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-medium text-[var(--naro-text-secondary)]">分享与角色卡导出</span>
          <Badge tone="outline">{character.spec_version.toUpperCase()}</Badge>
        </div>
        <Button variant="ghost" size="sm" onClick={() => void handleCopyShareLink()} className="h-9 w-full">
          <Share2 className="h-3.5 w-3.5" aria-hidden="true" />
          复制分享链接
        </Button>
        <div className="grid grid-cols-2 gap-2">
          {EXPORT_ACTIONS.map(({ format, label, Icon }) => (
            <Button
              key={format}
              variant="ghost"
              size="sm"
              loading={exportingFormat === format}
              disabled={exportingFormat !== null && exportingFormat !== format}
              onClick={() => void handleExport(format)}
              className="h-9 w-full"
            >
              <Icon className="h-3.5 w-3.5" aria-hidden="true" />
              {label}
            </Button>
          ))}
        </div>
      </SurfaceCard>

      <TipCreatorDialog
        open={tipOpen}
        onOpenChange={setTipOpen}
        characterId={character.id}
        characterName={character.name}
        creatorName={character.creator.username}
        onSuccess={() => {
          void queryClient.invalidateQueries({ queryKey: queryKeys.characterTips(character.id) })
          void queryClient.invalidateQueries({ queryKey: queryKeys.characterComments(character.id) })
        }}
      />
    </div>
  )
}
