import { Table, Tag } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { TrendingUp } from 'lucide-react'
import { useMemo } from 'react'
import type { ApiSchema } from '@/types/api'
import { formatInteger } from '@/utils/format'

const BAR_WIDTH_CLASSES = [
  'w-0',
  'w-[5%]',
  'w-[10%]',
  'w-[15%]',
  'w-[20%]',
  'w-[25%]',
  'w-[30%]',
  'w-[35%]',
  'w-[40%]',
  'w-[45%]',
  'w-[50%]',
  'w-[55%]',
  'w-[60%]',
  'w-[65%]',
  'w-[70%]',
  'w-[75%]',
  'w-[80%]',
  'w-[85%]',
  'w-[90%]',
  'w-[95%]',
  'w-full',
] as const

function computeBarWidthClass(value: number, max: number): string {
  if (value <= 0 || max <= 0) {
    return BAR_WIDTH_CLASSES[0]
  }
  const ratio = Math.min(1, value / max)
  const step = Math.max(1, Math.min(BAR_WIDTH_CLASSES.length - 1, Math.round(ratio * (BAR_WIDTH_CLASSES.length - 1))))
  return BAR_WIDTH_CLASSES[step]
}

interface MetricBarCellProps {
  value: number
  max: number
  barColorClass: string
}

function MetricBarCell({ value, max, barColorClass }: MetricBarCellProps) {
  const widthClass = computeBarWidthClass(value, max)
  return (
    <div className="flex flex-col gap-1">
      <span className="font-medium tabular-nums text-[var(--sa-text)]">{formatInteger(value)}</span>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--sa-surface-2)]">
        <div className={`h-full rounded-full transition-all duration-300 ${barColorClass} ${widthClass}`} />
      </div>
    </div>
  )
}

export interface TrendStripCardProps {
  points: ApiSchema<'DashboardTrendPoint'>[]
  loading?: boolean
}

/**
 * 近 7 日运营活跃与双币资金流水趋势卡。
 * 基于结构化表格与 Tailwind CSS 比例条展示每日新增用户、消息轮次及星元/月华流水。
 */
export function TrendStripCard({ points, loading = false }: TrendStripCardProps) {
  const stats = useMemo(() => {
    let maxUsers = 0
    let maxMessages = 0
    let maxStar = 0
    let maxMoon = 0
    let totalUsers = 0
    let totalMessages = 0
    let totalStar = 0
    let totalMoon = 0

    for (const item of points) {
      maxUsers = Math.max(maxUsers, item.new_users)
      maxMessages = Math.max(maxMessages, item.chat_messages)
      maxStar = Math.max(maxStar, item.star_volume)
      maxMoon = Math.max(maxMoon, item.moon_volume)
      totalUsers += item.new_users
      totalMessages += item.chat_messages
      totalStar += item.star_volume
      totalMoon += item.moon_volume
    }

    return {
      maxUsers,
      maxMessages,
      maxStar,
      maxMoon,
      totalUsers,
      totalMessages,
      totalStar,
      totalMoon,
    }
  }, [points])

  const columns: ColumnsType<ApiSchema<'DashboardTrendPoint'>> = useMemo(
    () => [
      {
        title: '统计日期 (UTC)',
        dataIndex: 'day',
        key: 'day',
        width: 140,
        render: (day: string) => <span className="font-mono text-xs text-[var(--sa-text-secondary)]">{day}</span>,
      },
      {
        title: '新增 C 端用户',
        dataIndex: 'new_users',
        key: 'new_users',
        width: 170,
        render: (value: number) => (
          <MetricBarCell value={value} max={stats.maxUsers} barColorClass="bg-emerald-500/85" />
        ),
      },
      {
        title: '新增对话消息',
        dataIndex: 'chat_messages',
        key: 'chat_messages',
        width: 170,
        render: (value: number) => (
          <MetricBarCell value={value} max={stats.maxMessages} barColorClass="bg-sky-500/85" />
        ),
      },
      {
        title: '星元流水总额',
        dataIndex: 'star_volume',
        key: 'star_volume',
        width: 180,
        render: (value: number) => <MetricBarCell value={value} max={stats.maxStar} barColorClass="bg-amber-500/85" />,
      },
      {
        title: '月华流水总额',
        dataIndex: 'moon_volume',
        key: 'moon_volume',
        width: 180,
        render: (value: number) => <MetricBarCell value={value} max={stats.maxMoon} barColorClass="bg-violet-500/85" />,
      },
    ],
    [stats.maxMessages, stats.maxMoon, stats.maxStar, stats.maxUsers],
  )

  return (
    <section className="sa-card flex min-w-0 flex-col gap-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <TrendingUp className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
          <h3 className="m-0 text-sm font-semibold text-[var(--sa-text)]">近 7 日新增用户与资金流水趋势</h3>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Tag color="green" className="tabular-nums">
            7 日新增用户 {formatInteger(stats.totalUsers)}
          </Tag>
          <Tag color="blue" className="tabular-nums">
            7 日消息 {formatInteger(stats.totalMessages)}
          </Tag>
          <Tag color="gold" className="tabular-nums">
            7 日星元流水 {formatInteger(stats.totalStar)}
          </Tag>
          <Tag color="purple" className="tabular-nums">
            7 日月华流水 {formatInteger(stats.totalMoon)}
          </Tag>
        </div>
      </div>

      <div className="min-w-0 overflow-x-auto">
        <Table<ApiSchema<'DashboardTrendPoint'>>
          rowKey="day"
          size="small"
          loading={loading}
          columns={columns}
          dataSource={points}
          pagination={false}
          scroll={{ x: 760 }}
          locale={{ emptyText: '暂无近 7 日运营趋势数据' }}
        />
      </div>
    </section>
  )
}
