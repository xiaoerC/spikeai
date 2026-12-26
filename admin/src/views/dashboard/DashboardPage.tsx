import { useQuery } from '@tanstack/react-query'
import { Alert, App as AntdApp, Button, Card, Descriptions, Tag } from 'antd'
import { Activity, RefreshCw, Server } from 'lucide-react'
import { extractErrorMessage, fetchHealth, fetchReady } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'

interface ProbeDetailEntry {
  key: string
  value: string
}

function formatProbeValue(value: unknown): string {
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  if (value === null || value === undefined) return '—'
  try {
    return JSON.stringify(value)
  } catch {
    return String(value)
  }
}

function toProbeEntries(payload: ApiSchema<'HealthData'> | ApiSchema<'ReadyData'>): ProbeDetailEntry[] {
  return Object.entries(payload).map(([key, value]) => ({
    key,
    value: formatProbeValue(value),
  }))
}

/**
 * 管理台系统连通性总览页。
 * 实时请求 `/api/v1/health` 与 `/api/v1/ready` 展示 FastAPI 后端及依赖就绪状态，无任何静态虚构 KPI。
 */
export function DashboardPage() {
  const { message } = AntdApp.useApp()

  const healthQuery = useQuery({
    queryKey: queryKeys.health(),
    queryFn: ({ signal }) => fetchHealth(signal),
  })

  const readyQuery = useQuery({
    queryKey: queryKeys.ready(),
    queryFn: ({ signal }) => fetchReady(signal),
  })

  const handleRefreshAll = async (): Promise<void> => {
    const [healthRes, readyRes] = await Promise.all([healthQuery.refetch(), readyQuery.refetch()])
    if (healthRes.isError || readyRes.isError) {
      message.error('部分后端探针未连通，请检查 FastAPI 服务与依赖状态')
      return
    }
    message.success('系统存活与就绪探针已同步更新')
  }

  const healthEntries = healthQuery.data ? toProbeEntries(healthQuery.data) : []
  const readyEntries = readyQuery.data ? toProbeEntries(readyQuery.data) : []

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-5">
      <div className="sa-card flex flex-wrap items-center justify-between gap-4 p-5">
        <div className="flex flex-col gap-1">
          <h2 className="m-0 text-base font-semibold text-[var(--sa-text)]">后端基础设施实时探针</h2>
          <p className="m-0 text-xs text-[var(--sa-text-muted)]">
            直接轮询 FastAPI `/api/v1/health` 与 `/api/v1/ready` 契约接口，真实反映当前网关与数据库连通状态。
          </p>
        </div>
        <Button
          type="primary"
          loading={healthQuery.isFetching || readyQuery.isFetching}
          icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
          onClick={() => {
            void handleRefreshAll()
          }}
        >
          立即重探
        </Button>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Card
          title={
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
              <span>存活探针 · /api/v1/health</span>
            </div>
          }
          extra={
            healthQuery.isPending ? (
              <Tag>探测中</Tag>
            ) : healthQuery.isError ? (
              <Tag color="error">未连通</Tag>
            ) : (
              <Tag color="success">{healthQuery.data.status}</Tag>
            )
          }
          loading={healthQuery.isPending}
        >
          {healthQuery.isError ? (
            <Alert
              type="error"
              showIcon
              message="存活探针请求失败"
              description={extractErrorMessage(healthQuery.error, '暂未获取到后端存活探针响应')}
            />
          ) : (
            <Descriptions column={1} size="small" bordered>
              {healthEntries.map((entry) => (
                <Descriptions.Item key={entry.key} label={entry.key}>
                  <span className="break-all font-mono text-xs">{entry.value}</span>
                </Descriptions.Item>
              ))}
            </Descriptions>
          )}
        </Card>

        <Card
          title={
            <div className="flex items-center gap-2">
              <Server className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
              <span>就绪探针 · /api/v1/ready</span>
            </div>
          }
          extra={
            readyQuery.isPending ? (
              <Tag>探测中</Tag>
            ) : readyQuery.isError ? (
              <Tag color="error">未就绪</Tag>
            ) : (
              <Tag color="success">{readyQuery.data.status}</Tag>
            )
          }
          loading={readyQuery.isPending}
        >
          {readyQuery.isError ? (
            <Alert
              type="warning"
              showIcon
              message="就绪探针暂未就绪"
              description={extractErrorMessage(readyQuery.error, '暂未获取到后端就绪探针响应')}
            />
          ) : (
            <Descriptions column={1} size="small" bordered>
              {readyEntries.map((entry) => (
                <Descriptions.Item key={entry.key} label={entry.key}>
                  <span className="break-all font-mono text-xs">{entry.value}</span>
                </Descriptions.Item>
              ))}
            </Descriptions>
          )}
        </Card>
      </div>
    </div>
  )
}
