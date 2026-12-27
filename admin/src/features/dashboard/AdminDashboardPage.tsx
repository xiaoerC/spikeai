import { useQuery } from '@tanstack/react-query'
import { Alert, App as AntdApp, Button, Skeleton, Tag } from 'antd'
import {
  Activity,
  Bot,
  Coins,
  Cpu,
  MessageSquare,
  MessagesSquare,
  RefreshCw,
  Server,
  Sparkles,
  Users,
} from 'lucide-react'
import type { ReactNode } from 'react'
import { TrendStripCard } from '@/features/dashboard/TrendStripCard'
import { fetchDashboardOverview } from '@/services/adminOpsApi'
import { extractErrorMessage, fetchHealth, fetchReady } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { formatDateTime, formatInteger } from '@/utils/format'

interface KpiCardItem {
  key: string
  label: string
  value: number
  hint: string
  icon: ReactNode
}

/**
 * 运营总览大盘页面。
 * 聚合实时 SQL 核心运营指标、近 7 日趋势及后端存活/就绪探针状态，零静态虚构数据。
 */
export function AdminDashboardPage() {
  const { message } = AntdApp.useApp()

  const overviewQuery = useQuery({
    queryKey: queryKeys.dashboardOverview(),
    queryFn: ({ signal }) => fetchDashboardOverview(signal),
  })

  const healthQuery = useQuery({
    queryKey: queryKeys.health(),
    queryFn: ({ signal }) => fetchHealth(signal),
  })

  const readyQuery = useQuery({
    queryKey: queryKeys.ready(),
    queryFn: ({ signal }) => fetchReady(signal),
  })

  const handleRefreshAll = async (): Promise<void> => {
    const [overviewRes, healthRes, readyRes] = await Promise.all([
      overviewQuery.refetch(),
      healthQuery.refetch(),
      readyQuery.refetch(),
    ])
    if (overviewRes.isError || healthRes.isError || readyRes.isError) {
      message.error('部分指标或基础设施探针刷新失败，请检查后端服务状态')
      return
    }
    message.success('运营大盘与基础设施探针已刷新')
  }

  const overview = overviewQuery.data
  const kpiCards: KpiCardItem[] = overview
    ? [
        {
          key: 'total_users',
          label: '总 C 端用户',
          value: overview.total_users,
          hint: `今日新增 +${formatInteger(overview.today_new_users)}`,
          icon: <Users className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />,
        },
        {
          key: 'published_characters',
          label: '已发布角色卡',
          value: overview.published_characters,
          hint: `待审草稿 ${formatInteger(overview.draft_characters)} · 封禁 ${formatInteger(overview.banned_characters)}`,
          icon: <Bot className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />,
        },
        {
          key: 'total_chat_sessions',
          label: '累计对话会话',
          value: overview.total_chat_sessions,
          hint: '全站有效叙事会话总数',
          icon: <MessageSquare className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />,
        },
        {
          key: 'total_chat_messages',
          label: '累计消息轮次',
          value: overview.total_chat_messages,
          hint: '全站有效对话消息总数',
          icon: <MessagesSquare className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />,
        },
        {
          key: 'total_star_coins_circulation',
          label: '星元流通总额',
          value: overview.total_star_coins_circulation,
          hint: '全站钱包星元余额合计',
          icon: <Coins className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />,
        },
        {
          key: 'total_moon_gems_circulation',
          label: '月华流通总额',
          value: overview.total_moon_gems_circulation,
          hint: '全站钱包月华余额合计',
          icon: <Sparkles className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />,
        },
        {
          key: 'active_llm_providers',
          label: '在线 LLM 渠道',
          value: overview.active_llm_providers,
          hint: '当前启用加密上游渠道数',
          icon: <Server className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />,
        },
        {
          key: 'enabled_llm_models',
          label: '启用模型目录',
          value: overview.enabled_llm_models,
          hint: '当前可供调度的模型数量',
          icon: <Cpu className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />,
        },
      ]
    : []

  const isRefreshing = overviewQuery.isFetching || healthQuery.isFetching || readyQuery.isFetching

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-5">
      <section className="sa-card flex flex-wrap items-center justify-between gap-4 p-5">
        <div className="flex min-w-0 flex-col gap-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="m-0 text-base font-semibold text-[var(--sa-text)]">实时运营大盘</h2>
            {healthQuery.isPending ? (
              <Tag>存活探测中</Tag>
            ) : healthQuery.isError ? (
              <Tag color="error">存活探针异常</Tag>
            ) : (
              <Tag color="success" icon={<Activity className="mr-1 inline h-3 w-3" aria-hidden="true" />}>
                API 存活 · {healthQuery.data.env}
              </Tag>
            )}
            {readyQuery.isPending ? (
              <Tag>就绪探测中</Tag>
            ) : readyQuery.isError ? (
              <Tag color="error">就绪探针异常</Tag>
            ) : readyQuery.data.status === 'ready' ? (
              <Tag color="success" className="tabular-nums">
                PG {readyQuery.data.postgres.latency_ms}ms · Redis {readyQuery.data.redis.latency_ms}ms
              </Tag>
            ) : (
              <Tag color="warning">基础设施降级</Tag>
            )}
          </div>
          <p className="m-0 text-xs text-[var(--sa-text-muted)] tabular-nums">
            数据聚合时间：{overview ? formatDateTime(overview.generated_at) : '等待实时查询…'}
          </p>
        </div>

        <Button
          type="primary"
          loading={isRefreshing}
          icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
          onClick={() => {
            void handleRefreshAll()
          }}
        >
          一键刷新
        </Button>
      </section>

      {readyQuery.data && readyQuery.data.status !== 'ready' ? (
        <Alert
          type="warning"
          showIcon
          message="部分后端基础设施处于降级状态"
          description={`PostgreSQL: ${readyQuery.data.postgres.status} (${readyQuery.data.postgres.detail || '正常'})；Redis: ${readyQuery.data.redis.status} (${readyQuery.data.redis.detail || '正常'})`}
        />
      ) : null}

      {overviewQuery.isError ? (
        <Alert
          type="error"
          showIcon
          message="运营大盘聚合指标加载失败"
          description={extractErrorMessage(overviewQuery.error, '暂未获取到运营大盘指标')}
          action={
            <Button
              size="small"
              onClick={() => {
                void overviewQuery.refetch()
              }}
            >
              重试
            </Button>
          }
        />
      ) : null}

      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {overviewQuery.isPending
          ? ['users', 'chars', 'sessions', 'messages', 'star', 'moon', 'providers', 'models'].map((slot) => (
              <div key={`kpi-skeleton-${slot}`} className="sa-card p-4">
                <Skeleton active title={{ width: '55%' }} paragraph={{ rows: 2 }} />
              </div>
            ))
          : kpiCards.map((card) => (
              <article key={card.key} className="sa-card flex min-w-0 flex-col gap-2.5 p-4">
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-xs font-medium text-[var(--sa-text-muted)]">{card.label}</span>
                  <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[var(--sa-accent-soft)]">
                    {card.icon}
                  </div>
                </div>
                <div className="text-2xl font-semibold tracking-tight tabular-nums text-[var(--sa-text)]">
                  {formatInteger(card.value)}
                </div>
                <div className="truncate border-t border-[var(--sa-border)] pt-2 text-xs tabular-nums text-[var(--sa-text-muted)]">
                  {card.hint}
                </div>
              </article>
            ))}
      </section>

      <TrendStripCard points={overview?.trend_7d ?? []} loading={overviewQuery.isPending} />
    </div>
  )
}
