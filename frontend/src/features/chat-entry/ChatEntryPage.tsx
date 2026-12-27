import { useQuery } from '@tanstack/react-query'
import { ArrowRight, Compass, History, LogIn, MessageSquare, Sparkles } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton, SurfaceCard } from '@/components/primitives/Card'
import { SessionDetailStage } from '@/features/chat-entry/SessionDetailStage'
import { fetchChatSessionDetail, fetchChatSessions } from '@/services/chatSessionApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { useAuthStore } from '@/stores/authStore'
import { formatRelativeTime } from '@/utils/sanitize'

const RECENT_SESSION_LIMIT = 12

/**
 * 对话入口页（承接 `/chat` 与 `/chat/:sessionId`）：
 * 直连真实后端会话接口，在有 `sessionId` 时展示角色、活跃分支、世界书与消息实态，在 `/chat` 展示最近活跃会话切换入口。
 */
export function ChatEntryPage() {
  const { sessionId } = useParams<{ sessionId?: string }>()
  const navigate = useNavigate()
  const user = useAuthStore((state) => state.user)
  const accessToken = useAuthStore((state) => state.accessToken)
  const openAuthModal = useAuthStore((state) => state.openAuthModal)
  const isAuthenticated = Boolean(user || accessToken)

  const sessionsQuery = useQuery({
    queryKey: queryKeys.sessions({ include_archived: false, page: 1, page_size: RECENT_SESSION_LIMIT }),
    queryFn: ({ signal }) =>
      fetchChatSessions({ include_archived: false, page: 1, page_size: RECENT_SESSION_LIMIT }, signal),
    enabled: isAuthenticated,
  })
  const detailQuery = useQuery({
    queryKey: queryKeys.sessionDetail(sessionId ?? ''),
    queryFn: ({ signal }) => fetchChatSessionDetail(sessionId ?? '', signal),
    enabled: isAuthenticated && Boolean(sessionId),
  })

  if (!isAuthenticated) {
    return (
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-5">
        <SurfaceCard className="p-6 md:p-8">
          <EmptyState
            icon={<MessageSquare className="h-5 w-5" aria-hidden="true" />}
            title="登录开启沉浸式角色叙事"
            description="登录后可接续最近活跃的对话分支、管理挂载的世界书上下文，或前往角色广场开启全新剧情。"
            action={
              <>
                <Button variant="primary" size="lg" onClick={() => openAuthModal('login')}>
                  <LogIn className="h-4 w-4" aria-hidden="true" />
                  登录 / 注册
                </Button>
                <Button variant="ghost" size="lg" onClick={() => navigate('/')}>
                  <Compass className="h-4 w-4" aria-hidden="true" />
                  去角色广场逛逛
                </Button>
              </>
            }
          />
        </SurfaceCard>
      </div>
    )
  }

  const recentSessions = sessionsQuery.data?.items ?? []

  if (sessionId) {
    if (detailQuery.isPending) {
      return (
        <div className="mx-auto grid w-full max-w-7xl grid-cols-1 gap-5 lg:grid-cols-12" aria-busy="true">
          <div className="flex flex-col gap-5 lg:col-span-8">
            <Skeleton className="h-48 w-full" />
            <Skeleton className="h-56 w-full" />
          </div>
          <Skeleton className="h-96 lg:col-span-4" />
        </div>
      )
    }
    if (detailQuery.isError || !detailQuery.data) {
      return (
        <div className="mx-auto flex w-full max-w-4xl flex-col gap-4">
          <SurfaceCard className="p-6">
            <EmptyState
              icon={<MessageSquare className="h-5 w-5" aria-hidden="true" />}
              title="无法加载指定会话详情"
              description={extractErrorMessage(detailQuery.error, '该会话可能已被删除或当前账号无权访问。')}
              action={
                <>
                  <Button variant="primary" size="sm" onClick={() => void detailQuery.refetch()}>
                    重试加载
                  </Button>
                  <Button variant="ghost" size="sm" onClick={() => navigate('/chat')}>
                    返回对话入口
                  </Button>
                  <Button variant="ghost" size="sm" onClick={() => navigate('/history')}>
                    查看历史会话
                  </Button>
                </>
              }
            />
          </SurfaceCard>
        </div>
      )
    }
    return (
      <SessionDetailStage
        session={detailQuery.data}
        recentSessions={recentSessions}
        refreshing={detailQuery.isFetching}
        onRefresh={() => void detailQuery.refetch()}
        onSelectSession={(nextId) => navigate(`/chat/${nextId}`)}
        onOpenHistory={() => navigate('/history')}
        onOpenDiscover={() => navigate('/')}
      />
    )
  }

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-5">
      <SurfaceCard className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div className="flex min-w-0 flex-col gap-1.5">
          <Badge tone="amber" className="w-fit">
            <Sparkles className="h-3 w-3" aria-hidden="true" />
            最近活跃对话
          </Badge>
          <h1 className="m-0 text-xl font-semibold tracking-tight text-[var(--naro-text)] md:text-2xl">
            选择一段故事继续叙事
          </h1>
          <p className="m-0 text-xs text-[var(--naro-text-muted)]">
            展示最近活跃的真实云端会话，点击卡片即可查看当前角色、分支与挂载世界书状态。
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="primary" size="md" onClick={() => navigate('/')}>
            <Compass className="h-4 w-4" aria-hidden="true" />
            去角色广场开启新故事
          </Button>
          <Button variant="ghost" size="md" onClick={() => navigate('/history')}>
            <History className="h-4 w-4" aria-hidden="true" />
            管理全部历史会话
          </Button>
        </div>
      </SurfaceCard>

      {sessionsQuery.isPending ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3" aria-busy="true">
          <Skeleton className="h-36 w-full" />
          <Skeleton className="h-36 w-full" />
          <Skeleton className="h-36 w-full" />
        </div>
      ) : sessionsQuery.isError ? (
        <SurfaceCard className="flex flex-col items-start gap-3 border-red-400/25 bg-[var(--naro-danger-soft)]">
          <p className="m-0 text-sm text-red-200">{extractErrorMessage(sessionsQuery.error, '最近会话加载失败')}</p>
          <Button variant="ghost" size="sm" onClick={() => void sessionsQuery.refetch()}>
            重新加载
          </Button>
        </SurfaceCard>
      ) : recentSessions.length === 0 ? (
        <EmptyState
          icon={<MessageSquare className="h-5 w-5" aria-hidden="true" />}
          title="尚无进行中的对话会话"
          description="从角色广场挑选一位心仪的角色卡，即可创建你的第一条剧情线。"
          action={
            <Button variant="primary" size="md" onClick={() => navigate('/')}>
              <Compass className="h-4 w-4" aria-hidden="true" />
              去角色广场开启新故事
            </Button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {recentSessions.map((item) => {
            const charName = item.character?.name ?? '未命名角色'
            const wbCount = item.mounted_worldbook_ids?.length ?? 0
            return (
              <SurfaceCard
                key={item.id}
                className="flex flex-col justify-between gap-4 transition-colors hover:border-amber-400/35"
              >
                <div className="flex items-start gap-3.5">
                  <div className="flex h-12 w-12 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-white/[0.1] bg-[var(--naro-amber-soft)] text-base font-semibold text-[var(--naro-amber-bright)]">
                    {item.character?.avatar_url ? (
                      <img src={item.character.avatar_url} alt={charName} className="h-full w-full object-cover" />
                    ) : (
                      <span aria-hidden="true">{(charName || item.title || 'N').slice(0, 1).toUpperCase()}</span>
                    )}
                  </div>
                  <div className="flex min-w-0 flex-1 flex-col gap-1">
                    <div className="flex items-center gap-1.5">
                      <Link
                        to={`/chat/${item.id}`}
                        className="truncate text-sm font-semibold text-[var(--naro-text)] no-underline hover:text-[var(--naro-amber-bright)]"
                      >
                        {item.title}
                      </Link>
                      {item.is_pinned ? <Badge tone="amber">置顶</Badge> : null}
                    </div>
                    <span className="truncate text-xs text-[var(--naro-text-secondary)]">{charName}</span>
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] tabular-nums text-[var(--naro-text-muted)]">
                      <span>{(item.message_count ?? 0).toLocaleString('zh-CN')} 条消息</span>
                      {wbCount > 0 ? <span>{wbCount} 本世界书</span> : null}
                      <span>{formatRelativeTime(item.last_message_at ?? item.updated_at)}</span>
                    </div>
                  </div>
                </div>
                <div className="flex items-center justify-end border-t border-white/[0.06] pt-3">
                  <Button variant="amber" size="sm" onClick={() => navigate(`/chat/${item.id}`)}>
                    进入会话
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Button>
                </div>
              </SurfaceCard>
            )
          })}
        </div>
      )}
    </div>
  )
}
