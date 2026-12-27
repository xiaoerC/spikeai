import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ChevronLeft,
  ChevronRight,
  Compass,
  History,
  LayoutGrid,
  List,
  LogIn,
  RefreshCw,
  Search,
  Sparkles,
  X,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton, SurfaceCard } from '@/components/primitives/Card'
import { ConfirmDialog } from '@/components/primitives/ConfirmDialog'
import { Input } from '@/components/primitives/Input'
import { HistoryActivityHero } from '@/features/history/HistoryActivityHero'
import { SessionPosterGridCard } from '@/features/history/SessionPosterGridCard'
import { SessionRowCard } from '@/features/history/SessionRowCard'
import {
  deleteChatSession,
  fetchChatSessionActivity,
  fetchChatSessions,
  updateChatSession,
} from '@/services/chatSessionApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { useAuthStore } from '@/stores/authStore'
import type { ApiSchema } from '@/types/api'

const PAGE_SIZE = 20
type SessionStatusFilter = 'active' | 'all' | 'archived'
type HistoryViewMode = 'timeline' | 'grid'

const STATUS_FILTER_OPTIONS: ReadonlyArray<{ value: SessionStatusFilter; label: string }> = [
  { value: 'active', label: '活跃会话' },
  { value: 'all', label: '包含已归档' },
  { value: 'archived', label: '仅看已归档' },
]
const TIMELINE_SKELETON_KEYS = ['tl-1', 'tl-2', 'tl-3', 'tl-4'] as const
const GRID_SKELETON_KEYS = ['gd-1', 'gd-2', 'gd-3', 'gd-4', 'gd-5', 'gd-6', 'gd-7', 'gd-8'] as const
const POSTER_GRID_CLASS = 'grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-5'

const EMPTY_COPY = {
  keyword: {
    title: '未匹配到符合关键词的会话',
    description: '尝试调整搜索关键词，或切换至「包含已归档」查看全部会话。',
  },
  archived: {
    title: '当前页暂无已归档会话',
    description: '你可以切换回活跃会话继续对话，或在会话操作栏中将完结剧情归档收纳。',
  },
  default: {
    title: '还没有任何对话会话',
    description: '前往角色广场挑选感兴趣的角色卡，开启你的第一段沉浸叙事。',
  },
} as const

/**
 * 过往对话会话与续玩工作台页面：
 * 集成「上次停在这里」续玩 Hero、近 7 日活跃柱状图、关键词实时检索、三态归档筛选与时间线/海报网格双视图。
 */
export function HistoryPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const user = useAuthStore((state) => state.user)
  const accessToken = useAuthStore((state) => state.accessToken)
  const openAuthModal = useAuthStore((state) => state.openAuthModal)

  const [searchText, setSearchText] = useState('')
  const [statusFilter, setStatusFilter] = useState<SessionStatusFilter>('active')
  const [viewMode, setViewMode] = useState<HistoryViewMode>('timeline')
  const [page, setPage] = useState(1)
  const [pendingDelete, setPendingDelete] = useState<ApiSchema<'ChatSessionSummaryData'> | null>(null)
  const [busySessionId, setBusySessionId] = useState<string | null>(null)

  const isAuthenticated = Boolean(user || accessToken)
  const includeArchivedParam = statusFilter !== 'active'

  const activityQuery = useQuery({
    queryKey: queryKeys.sessionActivity(),
    queryFn: ({ signal }) => fetchChatSessionActivity(signal),
    enabled: isAuthenticated,
  })

  const sessionsQuery = useQuery({
    queryKey: queryKeys.sessions({ include_archived: includeArchivedParam, page, page_size: PAGE_SIZE }),
    queryFn: ({ signal }) =>
      fetchChatSessions({ include_archived: includeArchivedParam, page, page_size: PAGE_SIZE }, signal),
    enabled: isAuthenticated,
  })

  const invalidateSessionCaches = (sessionId?: string) =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: queryKeys.sessions() }),
      queryClient.invalidateQueries({ queryKey: queryKeys.sessionActivity() }),
      ...(sessionId ? [queryClient.invalidateQueries({ queryKey: queryKeys.sessionDetail(sessionId) })] : []),
    ])

  const updateMutation = useMutation({
    mutationFn: async (vars: {
      sessionId: string
      payload: ApiSchema<'UpdateSessionRequest'>
      successMessage: string
    }) => {
      setBusySessionId(vars.sessionId)
      try {
        return { updated: await updateChatSession(vars.sessionId, vars.payload), successMessage: vars.successMessage }
      } finally {
        setBusySessionId(null)
      }
    },
    onSuccess: async ({ updated, successMessage }) => {
      await invalidateSessionCaches(updated.id)
      toast.success(successMessage)
    },
    onError: (err) => toast.error(extractErrorMessage(err, '会话更新失败，请稍后重试')),
  })

  const deleteMutation = useMutation({
    mutationFn: async (sessionId: string) => {
      setBusySessionId(sessionId)
      try {
        return await deleteChatSession(sessionId)
      } finally {
        setBusySessionId(null)
      }
    },
    onSuccess: async (_, sessionId) => {
      setPendingDelete(null)
      queryClient.removeQueries({ queryKey: queryKeys.sessionDetail(sessionId) })
      await invalidateSessionCaches()
      toast.success('会话及其分支记录已删除')
    },
    onError: (err) => toast.error(extractErrorMessage(err, '删除会话失败，请稍后重试')),
  })

  const rawItems = sessionsQuery.data?.items ?? []
  const visibleItems = useMemo(() => {
    const keyword = searchText.trim().toLowerCase()
    return rawItems
      .filter((item) => {
        if (statusFilter === 'archived' && !item.is_archived) return false
        if (statusFilter === 'active' && item.is_archived) return false
        if (!keyword) return true
        return [item.title, item.character?.name ?? '', item.character?.tagline ?? ''].some((t) =>
          t.toLowerCase().includes(keyword),
        )
      })
      .sort((a, b) => Number(Boolean(b.is_pinned)) - Number(Boolean(a.is_pinned)))
  }, [rawItems, searchText, statusFilter])

  const handleSelectStatusFilter = (nextStatus: SessionStatusFilter) => {
    setStatusFilter(nextStatus)
    setPage(1)
  }

  const handleTogglePin = (session: ApiSchema<'ChatSessionSummaryData'>) =>
    updateMutation.mutate({
      sessionId: session.id,
      payload: { is_pinned: !session.is_pinned },
      successMessage: session.is_pinned ? '已取消置顶' : '已置顶该会话',
    })

  const handleToggleArchive = (session: ApiSchema<'ChatSessionSummaryData'>) =>
    updateMutation.mutate({
      sessionId: session.id,
      payload: { is_archived: !session.is_archived },
      successMessage: session.is_archived ? '已从归档恢复会话' : '会话已归档',
    })

  const handleRename = (session: ApiSchema<'ChatSessionSummaryData'>, nextTitle: string) =>
    updateMutation
      .mutateAsync({ sessionId: session.id, payload: { title: nextTitle }, successMessage: '会话标题已更新' })
      .then(() => undefined)

  if (!isAuthenticated) {
    return (
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-5">
        <SurfaceCard className="p-6 md:p-8">
          <EmptyState
            icon={<History className="h-5 w-5" aria-hidden="true" />}
            title="登录后查看你的全部历史对话"
            description="所有角色会话、分支树进度与归档记录均随账号云端同步，随时跨设备续写剧情。"
            action={
              <>
                <Button variant="primary" size="md" onClick={() => openAuthModal('login')}>
                  <LogIn className="h-4 w-4" aria-hidden="true" />
                  立即登录
                </Button>
                <Button variant="ghost" size="md" onClick={() => navigate('/')}>
                  <Compass className="h-4 w-4" aria-hidden="true" />
                  浏览角色广场
                </Button>
              </>
            }
          />
        </SurfaceCard>
      </div>
    )
  }

  const total = sessionsQuery.data?.total ?? 0
  const currentPage = sessionsQuery.data?.page ?? page
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const hasMore = sessionsQuery.data?.has_more ?? currentPage < totalPages
  const hasKeyword = Boolean(searchText.trim())
  const emptyCopy = EMPTY_COPY[hasKeyword ? 'keyword' : statusFilter === 'archived' ? 'archived' : 'default']
  const isRefreshing =
    (sessionsQuery.isFetching && !sessionsQuery.isPending) || (activityQuery.isFetching && !activityQuery.isPending)
  const handleOpenSession = (sessionId: string) => navigate(`/chat/${sessionId}`)

  const emptyAction = hasKeyword ? (
    <Button variant="ghost" size="sm" onClick={() => setSearchText('')}>
      清空搜索词
    </Button>
  ) : statusFilter === 'archived' ? (
    <Button variant="ghost" size="sm" onClick={() => handleSelectStatusFilter('active')}>
      查看活跃会话
    </Button>
  ) : (
    <Button variant="primary" size="md" onClick={() => navigate('/')}>
      <Compass className="h-4 w-4" aria-hidden="true" />
      前往角色广场
    </Button>
  )

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-5">
      <HistoryActivityHero
        activity={activityQuery.data}
        loading={activityQuery.isPending}
        onOpenSession={handleOpenSession}
        onExploreMarket={() => navigate('/')}
      />

      <SurfaceCard className="flex flex-col gap-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex flex-col gap-1">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="m-0 text-xl font-semibold tracking-tight text-[var(--naro-text)] md:text-2xl">
                历史对话中心
              </h1>
              <Badge tone="amber" className="tabular-nums">
                {total.toLocaleString('zh-CN')} 个会话
              </Badge>
            </div>
            <p className="m-0 text-xs text-[var(--naro-text-muted)]">
              按角色或标题快速检索，支持时间线与海报网格双视图切换、置顶常驻、归档收纳与一键续写。
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="amber" size="sm" onClick={() => navigate('/')}>
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              去广场开启新故事
            </Button>
            <Button
              variant="ghost"
              size="icon"
              aria-label="刷新会话列表"
              loading={isRefreshing}
              onClick={() => void Promise.all([sessionsQuery.refetch(), activityQuery.refetch()])}
            >
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
            </Button>
          </div>
        </div>

        <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
          <div className="relative min-w-0 flex-1">
            <Search
              className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--naro-text-muted)]"
              aria-hidden="true"
            />
            <Input
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              placeholder="搜索当前页会话标题或角色名称..."
              aria-label="搜索会话标题或角色名"
              className="pl-10 pr-10"
            />
            {searchText ? (
              <Button
                variant="subtle"
                size="icon"
                aria-label="清空搜索词"
                onClick={() => setSearchText('')}
                className="absolute right-1.5 top-1/2 h-7 w-7 -translate-y-1/2"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
              </Button>
            ) : null}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2.5 lg:justify-end">
            <div
              role="group"
              aria-label="按会话归档状态筛选"
              className="inline-flex flex-wrap items-center gap-1 rounded-xl border border-white/[0.1] bg-white/[0.03] p-1"
            >
              {STATUS_FILTER_OPTIONS.map((option) => (
                <Button
                  key={option.value}
                  variant={statusFilter === option.value ? 'amber' : 'subtle'}
                  size="sm"
                  aria-pressed={statusFilter === option.value}
                  onClick={() => handleSelectStatusFilter(option.value)}
                >
                  {option.label}
                </Button>
              ))}
            </div>

            <div
              role="group"
              aria-label="切换列表与海报网格视图"
              className="inline-flex items-center gap-1 rounded-xl border border-white/[0.1] bg-white/[0.03] p-1"
            >
              <Button
                variant={viewMode === 'timeline' ? 'primary' : 'subtle'}
                size="sm"
                aria-pressed={viewMode === 'timeline'}
                onClick={() => setViewMode('timeline')}
              >
                <List className="h-3.5 w-3.5" aria-hidden="true" />
                时间线
              </Button>
              <Button
                variant={viewMode === 'grid' ? 'primary' : 'subtle'}
                size="sm"
                aria-pressed={viewMode === 'grid'}
                onClick={() => setViewMode('grid')}
              >
                <LayoutGrid className="h-3.5 w-3.5" aria-hidden="true" />
                海报网格
              </Button>
            </div>
          </div>
        </div>
      </SurfaceCard>

      {sessionsQuery.isPending ? (
        <div aria-busy="true" className={viewMode === 'grid' ? POSTER_GRID_CLASS : 'flex flex-col gap-3'}>
          {(viewMode === 'grid' ? GRID_SKELETON_KEYS : TIMELINE_SKELETON_KEYS).map((key) => (
            <Skeleton key={key} className={viewMode === 'grid' ? 'aspect-[3/4] w-full rounded-2xl' : 'h-22 w-full'} />
          ))}
        </div>
      ) : sessionsQuery.isError ? (
        <SurfaceCard className="flex flex-col items-start gap-3 border-red-400/25 bg-[var(--naro-danger-soft)]">
          <p className="m-0 text-sm text-red-200">{extractErrorMessage(sessionsQuery.error, '历史会话加载失败')}</p>
          <Button variant="ghost" size="sm" onClick={() => void sessionsQuery.refetch()}>
            重新加载
          </Button>
        </SurfaceCard>
      ) : visibleItems.length === 0 ? (
        <EmptyState
          icon={<History className="h-5 w-5" aria-hidden="true" />}
          title={emptyCopy.title}
          description={emptyCopy.description}
          action={emptyAction}
        />
      ) : (
        <div className={viewMode === 'grid' ? POSTER_GRID_CLASS : 'flex flex-col gap-3'}>
          {visibleItems.map((session) =>
            viewMode === 'grid' ? (
              <SessionPosterGridCard
                key={session.id}
                session={session}
                busy={busySessionId === session.id}
                onOpen={handleOpenSession}
                onTogglePin={handleTogglePin}
                onToggleArchive={handleToggleArchive}
                onRequestDelete={setPendingDelete}
              />
            ) : (
              <SessionRowCard
                key={session.id}
                session={session}
                busy={busySessionId === session.id}
                onOpen={handleOpenSession}
                onTogglePin={handleTogglePin}
                onToggleArchive={handleToggleArchive}
                onRename={handleRename}
                onRequestDelete={setPendingDelete}
              />
            ),
          )}
        </div>
      )}

      {total > PAGE_SIZE ? (
        <SurfaceCard className="flex flex-wrap items-center justify-between gap-2 py-3 text-xs tabular-nums text-[var(--naro-text-muted)]">
          <span>
            共 {total.toLocaleString('zh-CN')} 条会话 · 第 {currentPage} / {totalPages} 页
          </span>
          <div className="flex items-center gap-2">
            <Button
              variant="ghost"
              size="sm"
              disabled={currentPage <= 1 || sessionsQuery.isFetching}
              onClick={() => setPage((prev) => Math.max(1, prev - 1))}
            >
              <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
              上一页
            </Button>
            <Button
              variant="ghost"
              size="sm"
              disabled={!hasMore || currentPage >= totalPages || sessionsQuery.isFetching}
              onClick={() => setPage((prev) => prev + 1)}
            >
              下一页
              <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Button>
          </div>
        </SurfaceCard>
      ) : null}

      <ConfirmDialog
        open={Boolean(pendingDelete)}
        onOpenChange={(nextOpen) => {
          if (!nextOpen) setPendingDelete(null)
        }}
        title="确认删除对话会话"
        description={
          pendingDelete
            ? `确定永久删除会话「${pendingDelete.title}」吗？该会话下的全部消息与分支节点将一并移除且无法恢复。`
            : ''
        }
        confirmLabel="永久删除"
        destructive
        loading={deleteMutation.isPending}
        onConfirm={() => {
          if (pendingDelete) deleteMutation.mutate(pendingDelete.id)
        }}
      />
    </div>
  )
}
