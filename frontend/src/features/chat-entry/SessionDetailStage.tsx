import {
  Archive,
  ArrowRight,
  BookOpen,
  Clock,
  Compass,
  GitBranch,
  History,
  Layers,
  MessageSquare,
  Pin,
  RefreshCw,
  Sliders,
} from 'lucide-react'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, SurfaceCard } from '@/components/primitives/Card'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'
import { formatDateTime, formatRelativeTime } from '@/utils/sanitize'

export interface SessionDetailStageProps {
  session: ApiSchema<'ChatSessionDetailData'>
  recentSessions: ApiSchema<'ChatSessionSummaryData'>[]
  refreshing: boolean
  onRefresh: () => void
  onSelectSession: (sessionId: string) => void
  onOpenHistory: () => void
  onOpenDiscover: () => void
}

/**
 * 选定对话会话的实态工作台视图：
 * 展示角色信息、总消息数、挂载世界书与活跃分支列表，并在右侧提供其他活跃会话的快捷切换栏。
 */
export function SessionDetailStage({
  session,
  recentSessions,
  refreshing,
  onRefresh,
  onSelectSession,
  onOpenHistory,
  onOpenDiscover,
}: SessionDetailStageProps) {
  const characterName = session.character?.name ?? '未命名角色'
  const avatarUrl = session.character?.avatar_url ?? ''
  const branches = session.branches ?? []
  const activeBranchCount = branches.filter((b) => (b.status ?? 'active') === 'active').length
  const metrics = [
    {
      label: '总消息数',
      value: (session.message_count ?? 0).toLocaleString('zh-CN'),
      icon: <MessageSquare className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />,
    },
    {
      label: '活跃分支',
      value: `${activeBranchCount} / ${branches.length}`,
      icon: <GitBranch className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />,
    },
    {
      label: '挂载世界书',
      value: String(session.mounted_worldbook_ids?.length ?? 0),
      icon: <BookOpen className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />,
    },
    {
      label: '叙事回合',
      value: String(session.narrative_state?.turn_count ?? 0),
      icon: <Layers className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />,
    },
  ]
  const contextSpecs = [
    { label: '玩家扮演称呼', value: session.control_panel?.user_name?.trim() || '未单独设置' },
    { label: '推理模型绑定', value: session.model_id ? '已指定会话专属模型' : '跟随系统默认路由' },
    { label: '酒馆预设绑定', value: session.preset_id ? '已绑定专属预设' : '默认叙事预设' },
  ]

  return (
    <div className="mx-auto grid w-full max-w-7xl grid-cols-1 gap-5 lg:grid-cols-12">
      <div className="flex min-w-0 flex-col gap-5 lg:col-span-8">
        <SurfaceCard className="flex flex-col gap-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex min-w-0 flex-1 items-start gap-4">
              <div className="flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-2xl border border-amber-400/30 bg-[var(--naro-amber-soft)] text-xl font-semibold text-[var(--naro-amber-bright)]">
                {avatarUrl ? (
                  <img src={avatarUrl} alt={characterName} className="h-full w-full object-cover" />
                ) : (
                  <span aria-hidden="true">{(characterName || session.title || 'N').slice(0, 1).toUpperCase()}</span>
                )}
              </div>
              <div className="flex min-w-0 flex-1 flex-col gap-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="m-0 truncate text-xl font-semibold tracking-tight text-[var(--naro-text)]">
                    {session.title}
                  </h1>
                  {session.is_pinned ? (
                    <Badge tone="amber">
                      <Pin className="h-3 w-3" aria-hidden="true" />
                      置顶
                    </Badge>
                  ) : null}
                  {session.is_archived ? (
                    <Badge tone="outline">
                      <Archive className="h-3 w-3" aria-hidden="true" />
                      已归档
                    </Badge>
                  ) : null}
                </div>
                <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--naro-text-secondary)]">
                  <span className="font-medium text-[var(--naro-amber-bright)]">{characterName}</span>
                  {session.character?.category ? <Badge tone="neutral">{session.character.category}</Badge> : null}
                  <span className="inline-flex items-center gap-1 tabular-nums text-[var(--naro-text-muted)]">
                    <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                    更新于 {formatRelativeTime(session.last_message_at ?? session.updated_at)}
                  </span>
                </div>
                {session.character?.tagline ? (
                  <p className="m-0 text-xs leading-relaxed text-[var(--naro-text-muted)]">
                    {session.character.tagline}
                  </p>
                ) : null}
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="ghost" size="sm" loading={refreshing} onClick={onRefresh}>
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                刷新
              </Button>
              <Button variant="ghost" size="sm" onClick={onOpenHistory}>
                <History className="h-3.5 w-3.5" aria-hidden="true" />
                历史会话
              </Button>
              <Button variant="amber" size="sm" onClick={onOpenDiscover}>
                <Compass className="h-3.5 w-3.5" aria-hidden="true" />
                角色广场
              </Button>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 tabular-nums">
            {metrics.map((m) => (
              <div
                key={m.label}
                className="flex flex-col gap-1 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3.5"
              >
                <span className="inline-flex items-center gap-1.5 text-[11px] text-[var(--naro-text-muted)]">
                  {m.icon}
                  {m.label}
                </span>
                <span className="text-xl font-semibold text-[var(--naro-text)]">{m.value}</span>
              </div>
            ))}
          </div>
        </SurfaceCard>

        <SurfaceCard className="flex flex-col gap-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <GitBranch className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
              <h2 className="m-0 text-base font-semibold text-[var(--naro-text)]">剧情分支列表</h2>
            </div>
            <Badge tone="neutral" className="tabular-nums">
              共 {branches.length} 条分支
            </Badge>
          </div>
          {branches.length === 0 ? (
            <EmptyState
              icon={<GitBranch className="h-5 w-5" aria-hidden="true" />}
              title="当前会话尚未创建分支记录"
              description="开始首轮对话后将自动初始化默认主线剧情分支。"
              className="py-8"
            />
          ) : (
            <ul className="m-0 flex list-none flex-col gap-2 p-0">
              {branches.map((branch) => {
                const isActive = branch.id === session.active_branch_id
                return (
                  <li
                    key={branch.id}
                    className={cn(
                      'flex flex-col gap-1 rounded-xl border px-3.5 py-3',
                      isActive
                        ? 'border-amber-400/35 bg-[var(--naro-amber-soft)]'
                        : 'border-white/[0.07] bg-white/[0.02]',
                    )}
                  >
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="truncate text-sm font-medium text-[var(--naro-text)]">{branch.name}</span>
                      {isActive ? <Badge tone="amber">当前活跃</Badge> : null}
                      {branch.is_default ? <Badge tone="success">默认主线</Badge> : null}
                      {branch.status === 'archived' ? <Badge tone="outline">已归档</Badge> : null}
                    </div>
                    <span className="text-[11px] tabular-nums text-[var(--naro-text-muted)]">
                      创建于 {formatDateTime(branch.created_at)} · 更新于 {formatRelativeTime(branch.updated_at)}
                    </span>
                  </li>
                )
              })}
            </ul>
          )}
        </SurfaceCard>

        <SurfaceCard className="flex flex-col gap-3">
          <div className="flex items-center gap-2">
            <Sliders className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
            <h2 className="m-0 text-base font-semibold text-[var(--naro-text)]">会话上下文装配状态</h2>
          </div>
          <dl className="m-0 grid grid-cols-1 gap-2.5 sm:grid-cols-3">
            {contextSpecs.map((spec) => (
              <div
                key={spec.label}
                className="flex flex-col gap-1 rounded-xl border border-white/[0.07] bg-white/[0.02] p-3"
              >
                <dt className="text-[11px] text-[var(--naro-text-muted)]">{spec.label}</dt>
                <dd className="m-0 truncate text-xs font-medium text-[var(--naro-text)]">{spec.value}</dd>
              </div>
            ))}
          </dl>
        </SurfaceCard>
      </div>

      <SurfaceCard className="flex flex-col justify-between gap-4 lg:col-span-4">
        <div className="flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="m-0 text-base font-semibold text-[var(--naro-text)]">切换其他会话</h2>
            <Badge tone="neutral" className="tabular-nums">
              {recentSessions.length}
            </Badge>
          </div>
          {recentSessions.length === 0 ? (
            <p className="m-0 text-xs text-[var(--naro-text-muted)]">暂无其他活跃会话。</p>
          ) : (
            <ul className="m-0 flex list-none flex-col gap-2 p-0">
              {recentSessions.map((item) => (
                <li key={item.id}>
                  <Button
                    variant="subtle"
                    size="md"
                    onClick={() => onSelectSession(item.id)}
                    className={cn(
                      'h-auto w-full justify-between rounded-xl border px-3 py-2.5 text-left',
                      item.id === session.id
                        ? 'border-amber-400/35 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]'
                        : 'border-white/[0.07] bg-white/[0.02] text-[var(--naro-text)] hover:border-white/[0.16]',
                    )}
                  >
                    <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                      <span className="truncate text-xs font-semibold">{item.title}</span>
                      <span className="truncate text-[11px] text-[var(--naro-text-muted)]">
                        {item.character?.name ?? '未命名角色'} · {item.message_count ?? 0} 条消息
                      </span>
                    </div>
                    <ArrowRight className="h-3.5 w-3.5 shrink-0 opacity-70" aria-hidden="true" />
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="border-t border-white/[0.06] pt-3">
          <Button variant="ghost" size="sm" className="w-full justify-between" onClick={onOpenHistory}>
            <span>管理全部历史会话</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
        </div>
      </SurfaceCard>
    </div>
  )
}
