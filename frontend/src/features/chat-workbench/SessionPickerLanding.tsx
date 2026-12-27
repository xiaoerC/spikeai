import { useQuery } from '@tanstack/react-query'
import { ArrowRight, Compass, LogIn, MessageSquare, Pin, Sparkles } from 'lucide-react'
import { useNavigate } from 'react-router'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton, SurfaceCard } from '@/components/primitives/Card'
import { fetchChatSessions } from '@/services/chatSessionApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { useAuthStore } from '@/stores/authStore'
import { formatCompactNumber, formatRelativeTime } from '@/utils/sanitize'

const SKELETON_KEYS = ['sk-1', 'sk-2', 'sk-3', 'sk-4', 'sk-5', 'sk-6'] as const

/**
 * `/chat` 无指定会话时的真实剧场入口：引导登录或直选最近活跃真实会话进入三栏工作台。
 */
export function SessionPickerLanding() {
  const navigate = useNavigate()
  const user = useAuthStore((s) => s.user)
  const openAuthModal = useAuthStore((s) => s.openAuthModal)

  const sessionsQuery = useQuery({
    queryKey: queryKeys.sessions({ include_archived: false, page: 1, page_size: 12 }),
    queryFn: ({ signal }) => fetchChatSessions({ include_archived: false, page: 1, page_size: 12 }, signal),
    enabled: Boolean(user),
  })

  if (!user) {
    return (
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-6 py-8">
        <SurfaceCard className="flex flex-col items-center gap-4 px-6 py-12 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-amber-400/30 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]">
            <MessageSquare className="h-6 w-6" aria-hidden="true" />
          </div>
          <div className="flex max-w-md flex-col gap-1.5">
            <h1 className="m-0 text-xl font-semibold text-[var(--naro-text)]">沉浸剧场对话工作台</h1>
            <p className="m-0 text-sm text-[var(--naro-text-secondary)]">
              登录后即可继续未完的故事分支、调用单轨世界书混合召回与 6-Tab 叙事状态机。
            </p>
          </div>
          <div className="flex flex-wrap items-center justify-center gap-3 pt-1">
            <Button variant="primary" size="lg" onClick={() => openAuthModal('login')}>
              <LogIn className="h-4 w-4" aria-hidden="true" />
              登录 / 注册
            </Button>
            <Button variant="ghost" size="lg" onClick={() => navigate('/')}>
              <Compass className="h-4 w-4" aria-hidden="true" />
              先逛角色广场
            </Button>
          </div>
        </SurfaceCard>
      </div>
    )
  }

  const items = sessionsQuery.data?.items ?? []

  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <div className="inline-flex w-fit items-center gap-1.5 rounded-full border border-amber-400/30 bg-[var(--naro-amber-soft)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--naro-amber-bright)]">
            <Sparkles className="h-3 w-3" aria-hidden="true" />
            <span>沉浸叙事剧场</span>
          </div>
          <h1 className="m-0 text-2xl font-semibold tracking-tight text-[var(--naro-text)]">继续你的故事</h1>
          <p className="m-0 text-sm text-[var(--naro-text-secondary)]">
            选择任意历史会话立即恢复上下文与剧情分支，或前往广场邂逅新角色。
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <Button variant="ghost" size="md" onClick={() => navigate('/history')}>
            管理全部历史
          </Button>
          <Button variant="primary" size="md" onClick={() => navigate('/')}>
            <Compass className="h-4 w-4" aria-hidden="true" />
            去广场开启新故事
          </Button>
        </div>
      </header>

      {sessionsQuery.isPending ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {SKELETON_KEYS.map((key) => (
            <Skeleton key={key} className="h-36 w-full rounded-2xl" />
          ))}
        </div>
      ) : sessionsQuery.isError ? (
        <EmptyState
          title="会话列表加载失败"
          description={extractErrorMessage(sessionsQuery.error, '暂时无法读取你的历史对话')}
          action={
            <Button variant="ghost" size="sm" onClick={() => void sessionsQuery.refetch()}>
              重新加载
            </Button>
          }
        />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<MessageSquare className="h-5 w-5" aria-hidden="true" />}
          title="还没有开启过剧情对话"
          description="前往角色广场挑选心仪的角色卡，点击「开始对话」即可自动创建主线分支与叙事状态机。"
          action={
            <Button variant="primary" size="md" onClick={() => navigate('/')}>
              <Compass className="h-4 w-4" aria-hidden="true" />
              探索角色广场
            </Button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((session) => (
            <SurfaceCard
              key={session.id}
              className="flex flex-col justify-between gap-4 transition-colors hover:border-amber-400/35"
            >
              <div className="flex items-start gap-3">
                {session.character?.avatar_url ? (
                  <img
                    src={session.character.avatar_url}
                    alt={session.character.name}
                    className="h-12 w-9 shrink-0 rounded-lg border border-white/[0.1] object-cover"
                  />
                ) : (
                  <div className="flex h-12 w-9 shrink-0 items-center justify-center rounded-lg border border-amber-400/25 bg-[var(--naro-amber-soft)] text-sm font-semibold text-[var(--naro-amber-bright)]">
                    {(session.character?.name || session.title || '叙').slice(0, 1)}
                  </div>
                )}
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1.5">
                    {session.is_pinned ? (
                      <Pin className="h-3 w-3 shrink-0 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                    ) : null}
                    <h2 className="m-0 truncate text-sm font-semibold text-[var(--naro-text)]">
                      {session.title || session.character?.name || '未命名剧情'}
                    </h2>
                  </div>
                  <p className="mt-0.5 mb-0 truncate text-xs text-[var(--naro-text-muted)]">
                    {session.character?.name || '角色档案'}
                  </p>
                </div>
              </div>

              <div className="flex items-center justify-between gap-2 border-t border-white/[0.06] pt-3">
                <div className="flex items-center gap-2">
                  <Badge tone="outline" className="tabular-nums">
                    {formatCompactNumber(session.message_count ?? 0)} 条消息
                  </Badge>
                  <span className="text-[11px] text-[var(--naro-text-muted)]">
                    {formatRelativeTime(session.last_message_at ?? session.updated_at)}
                  </span>
                </div>
                <Button variant="ghost" size="sm" onClick={() => navigate(`/chat/${session.id}`)}>
                  进入
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Button>
              </div>
            </SurfaceCard>
          ))}
        </div>
      )}
    </div>
  )
}
