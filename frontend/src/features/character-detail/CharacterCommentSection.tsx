import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight, Coins, CornerDownRight, MessageSquare, Send, Trash2, X } from 'lucide-react'
import { type FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton, SurfaceCard } from '@/components/primitives/Card'
import { ConfirmDialog } from '@/components/primitives/ConfirmDialog'
import { Textarea } from '@/components/primitives/Input'
import { createCharacterComment, deleteCharacterComment, fetchCharacterComments } from '@/services/characterApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { useAuthStore } from '@/stores/authStore'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'
import { formatCompactNumber, formatRelativeTime } from '@/utils/sanitize'

const COMMENTS_PAGE_SIZE = 10
const MAX_COMMENT_LENGTH = 1000

type CommentSortOrder = 'latest' | 'oldest'

const COMMENT_SORT_OPTIONS: ReadonlyArray<{ value: CommentSortOrder; label: string }> = [
  { value: 'latest', label: '最新' },
  { value: 'oldest', label: '最早' },
]

export interface CharacterCommentSectionProps {
  characterId: string
  characterCreatorId: string
  initialCommentCount?: number
}

/**
 * 角色详情页社区评论与楼中楼回复模块。
 * 支持最新/最早排序切换、玩家等级与打赏支持徽标展示、分页浏览、楼中楼回复及二次确认安全删评。
 */
export function CharacterCommentSection({
  characterId,
  characterCreatorId,
  initialCommentCount = 0,
}: CharacterCommentSectionProps) {
  const queryClient = useQueryClient()
  const user = useAuthStore((s) => s.user)
  const openAuthModal = useAuthStore((s) => s.openAuthModal)

  const [page, setPage] = useState(1)
  const [sort, setSort] = useState<CommentSortOrder>('latest')
  const [draft, setDraft] = useState('')
  const [replyTarget, setReplyTarget] = useState<ApiSchema<'CharacterCommentData'> | null>(null)
  const [pendingDelete, setPendingDelete] = useState<ApiSchema<'CharacterCommentData'> | null>(null)
  const textareaRef = useRef<HTMLTextAreaElement | null>(null)

  useEffect(() => {
    if (!characterId) return
    setPage(1)
    setSort('latest')
    setReplyTarget(null)
    setPendingDelete(null)
    setDraft('')
  }, [characterId])

  const commentsQuery = useQuery({
    queryKey: queryKeys.characterComments(characterId, page, sort),
    queryFn: ({ signal }) => fetchCharacterComments(characterId, { sort, page, page_size: COMMENTS_PAGE_SIZE }, signal),
    enabled: Boolean(characterId),
  })

  const items = commentsQuery.data?.items ?? []
  const totalComments = commentsQuery.data?.total ?? initialCommentCount
  const hasMore = Boolean(commentsQuery.data?.has_more)
  const totalPages = Math.max(1, Math.ceil(totalComments / COMMENTS_PAGE_SIZE))

  const commentById = useMemo(() => {
    const map = new Map<string, ApiSchema<'CharacterCommentData'>>()
    for (const item of items) {
      map.set(item.id, item)
    }
    return map
  }, [items])

  const createMutation = useMutation({
    mutationFn: (payload: ApiSchema<'CharacterCommentCreateRequest'>) => createCharacterComment(characterId, payload),
    onSuccess: async () => {
      const wasReply = Boolean(replyTarget)
      setDraft('')
      setReplyTarget(null)
      setPage(1)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.characterComments(characterId) }),
        queryClient.invalidateQueries({ queryKey: queryKeys.character(characterId) }),
      ])
      toast.success(wasReply ? '回复已发表' : '评论已发表')
    },
    onError: (err) => {
      toast.error(extractErrorMessage(err, '发表评论失败，请稍后重试'))
    },
  })

  const deleteMutation = useMutation({
    mutationFn: (commentId: string) => deleteCharacterComment(characterId, commentId),
    onSuccess: async () => {
      setPendingDelete(null)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.characterComments(characterId) }),
        queryClient.invalidateQueries({ queryKey: queryKeys.character(characterId) }),
      ])
      toast.success('评论已删除')
    },
    onError: (err) => {
      toast.error(extractErrorMessage(err, '删除评论失败，请稍后重试'))
    },
  })

  const handleSortChange = (nextSort: CommentSortOrder) => {
    if (nextSort === sort) return
    setSort(nextSort)
    setPage(1)
  }

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!user) {
      openAuthModal('login')
      return
    }
    const content = draft.trim()
    if (!content) {
      toast.error('请先输入评论内容')
      return
    }
    createMutation.mutate({
      content,
      parent_id: replyTarget?.id ?? null,
    })
  }

  const handleSelectReply = (comment: ApiSchema<'CharacterCommentData'>) => {
    if (!user) {
      openAuthModal('login')
      return
    }
    setReplyTarget(comment)
    textareaRef.current?.focus()
  }

  return (
    <SurfaceCard className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <MessageSquare className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
          <h2 className="m-0 text-base font-semibold text-[var(--naro-text)]">社区评论</h2>
          <Badge tone="neutral" className="tabular-nums">
            {totalComments}
          </Badge>
        </div>

        <div
          className="inline-flex items-center gap-1 rounded-lg border border-white/[0.08] bg-white/[0.03] p-0.5"
          role="group"
          aria-label="评论排序方式"
        >
          {COMMENT_SORT_OPTIONS.map((option) => {
            const active = sort === option.value
            return (
              <Button
                key={option.value}
                variant="subtle"
                size="sm"
                aria-pressed={active}
                onClick={() => handleSortChange(option.value)}
                className={cn(
                  'h-7 px-2.5 text-xs',
                  active && 'bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
                )}
              >
                {option.label}
              </Button>
            )
          })}
        </div>
      </div>

      <form onSubmit={handleSubmit} className="flex flex-col gap-3" noValidate>
        {replyTarget ? (
          <div className="flex items-center justify-between gap-2 rounded-xl border border-amber-400/25 bg-[var(--naro-amber-soft)] px-3 py-2 text-xs">
            <div className="flex min-w-0 items-center gap-1.5 text-[var(--naro-amber-bright)]">
              <CornerDownRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="truncate">
                正在回复 @{replyTarget.username}：{replyTarget.content}
              </span>
            </div>
            <Button
              variant="subtle"
              size="icon"
              aria-label="取消回复"
              onClick={() => setReplyTarget(null)}
              className="h-6 w-6 shrink-0 rounded-md"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </Button>
          </div>
        ) : null}

        <Textarea
          ref={textareaRef}
          rows={3}
          maxLength={MAX_COMMENT_LENGTH}
          placeholder={
            user
              ? replyTarget
                ? `回复 @${replyTarget.username}...`
                : '分享你的剧情体验、角色评价或创作建议...'
              : '登录后即可发表评论与参与楼中楼讨论'
          }
          value={draft}
          disabled={createMutation.isPending}
          onChange={(e) => setDraft(e.target.value)}
          aria-label="评论输入框"
        />

        <div className="flex items-center justify-between gap-3">
          <span className="text-xs tabular-nums text-[var(--naro-text-muted)]">
            {draft.length} / {MAX_COMMENT_LENGTH}
          </span>
          {user ? (
            <Button
              type="submit"
              variant="primary"
              size="sm"
              loading={createMutation.isPending}
              disabled={!draft.trim()}
            >
              <Send className="h-3.5 w-3.5" aria-hidden="true" />
              {replyTarget ? '发送回复' : '发表评论'}
            </Button>
          ) : (
            <Button variant="primary" size="sm" onClick={() => openAuthModal('login')}>
              登录后发表评论
            </Button>
          )}
        </div>
      </form>

      {commentsQuery.isPending ? (
        <div className="flex flex-col gap-3">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
        </div>
      ) : commentsQuery.isError ? (
        <div className="flex flex-col items-start gap-2.5 rounded-xl border border-red-400/25 bg-[var(--naro-danger-soft)] p-4">
          <p className="m-0 text-xs text-red-200">{extractErrorMessage(commentsQuery.error, '评论列表加载失败')}</p>
          <Button variant="ghost" size="sm" onClick={() => void commentsQuery.refetch()}>
            重新加载评论
          </Button>
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          icon={<MessageSquare className="h-5 w-5" aria-hidden="true" />}
          title="还没有评论"
          description="成为第一位分享角色互动体验的读者吧。"
        />
      ) : (
        <div className="flex flex-col gap-3">
          {items.map((comment) => {
            const canDelete = Boolean(user && (user.user_id === comment.user_id || user.user_id === characterCreatorId))
            const parentComment = comment.parent_id ? commentById.get(comment.parent_id) : undefined
            const isCreatorAuthor = comment.user_id === characterCreatorId
            const playerLevel = comment.player_level ?? 1
            const creatorLevel = comment.creator_level ?? 1
            const tippedTotal = comment.tipped_total ?? 0

            return (
              <article
                key={comment.id}
                className="flex flex-col gap-2.5 rounded-xl border border-white/[0.07] bg-white/[0.02] p-4"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex min-w-0 items-center gap-2.5">
                    {comment.avatar_url ? (
                      <img
                        src={comment.avatar_url}
                        alt={comment.username}
                        className="h-8 w-8 shrink-0 rounded-full border border-white/[0.1] object-cover"
                      />
                    ) : (
                      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-white/[0.1] bg-white/[0.05] text-xs font-semibold text-[var(--naro-text-secondary)]">
                        {comment.username.slice(0, 1).toUpperCase()}
                      </div>
                    )}
                    <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                      <span className="truncate text-sm font-medium text-[var(--naro-text)]">{comment.username}</span>
                      <Badge tone="neutral" className="tabular-nums">
                        Lv.{playerLevel}
                      </Badge>
                      {creatorLevel > 1 ? (
                        <Badge tone="outline" className="tabular-nums">
                          C{creatorLevel}
                        </Badge>
                      ) : null}
                      {isCreatorAuthor ? <Badge tone="amber">创作者</Badge> : null}
                      {tippedTotal > 0 ? (
                        <Badge tone="amber" className="tabular-nums">
                          <Coins className="h-3 w-3" aria-hidden="true" />
                          已打赏 {formatCompactNumber(tippedTotal)} 币
                        </Badge>
                      ) : null}
                      <span className="text-xs text-[var(--naro-text-muted)]">
                        {formatRelativeTime(comment.created_at)}
                      </span>
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-1">
                    <Button variant="subtle" size="sm" onClick={() => handleSelectReply(comment)} className="h-7 px-2">
                      <CornerDownRight className="h-3.5 w-3.5" aria-hidden="true" />
                      回复
                    </Button>
                    {canDelete ? (
                      <Button
                        variant="subtle"
                        size="sm"
                        aria-label="删除评论"
                        onClick={() => setPendingDelete(comment)}
                        className="h-7 px-2 text-[var(--naro-danger)] hover:bg-red-500/15 hover:text-red-300"
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        删除
                      </Button>
                    ) : null}
                  </div>
                </div>

                {comment.parent_id ? (
                  <div className="flex items-center gap-1.5 rounded-lg border-l-2 border-amber-400/50 bg-white/[0.03] px-3 py-1.5 text-xs text-[var(--naro-text-muted)]">
                    <CornerDownRight
                      className="h-3.5 w-3.5 shrink-0 text-[var(--naro-amber-bright)]"
                      aria-hidden="true"
                    />
                    <span className="truncate">
                      {parentComment ? `回复 @${parentComment.username}：${parentComment.content}` : '回复关联评论'}
                    </span>
                  </div>
                ) : null}

                <p className="m-0 whitespace-pre-wrap break-words text-sm leading-relaxed text-[var(--naro-text-secondary)]">
                  {comment.content}
                </p>
              </article>
            )
          })}
        </div>
      )}

      {totalPages > 1 || page > 1 || hasMore ? (
        <div className="flex items-center justify-between gap-3 border-t border-white/[0.06] pt-3">
          <Button
            variant="ghost"
            size="sm"
            disabled={page <= 1 || commentsQuery.isFetching}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
          >
            <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            上一页
          </Button>
          <span className="text-xs tabular-nums text-[var(--naro-text-muted)]">
            第 {page} / {totalPages} 页
          </span>
          <Button
            variant="ghost"
            size="sm"
            disabled={!hasMore || commentsQuery.isFetching}
            onClick={() => setPage((p) => p + 1)}
          >
            下一页
            <ChevronRight className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>
      ) : null}

      <ConfirmDialog
        open={Boolean(pendingDelete)}
        onOpenChange={(nextOpen) => {
          if (!nextOpen) setPendingDelete(null)
        }}
        title="删除评论"
        description="确认删除这条评论吗？删除后将无法恢复。"
        confirmLabel="确认删除"
        cancelLabel="取消"
        destructive
        loading={deleteMutation.isPending}
        onConfirm={() => {
          if (!pendingDelete) return
          deleteMutation.mutate(pendingDelete.id)
        }}
      />
    </SurfaceCard>
  )
}
