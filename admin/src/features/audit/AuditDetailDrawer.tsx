import { Alert, App, Button, Descriptions, Drawer, Tag, Tooltip } from 'antd'
import { Copy, FileJson, ShieldCheck } from 'lucide-react'
import { type ReactNode, useMemo } from 'react'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatDateTime } from '@/utils/format'

export interface AuditBadgeMeta {
  label: string
  shortLabel: string
  color: string
}

export const AUDIT_ACTOR_TYPE_META: Record<ApiSchema<'AuditLogOut'>['actor_type'], AuditBadgeMeta> = {
  admin: { label: '管理员 (admin)', shortLabel: '管理员', color: 'geekblue' },
  client: { label: 'C 端用户 (client)', shortLabel: 'C 端用户', color: 'cyan' },
  system: { label: '系统任务 (system)', shortLabel: '系统', color: 'purple' },
}

export const AUDIT_STATUS_META: Record<ApiSchema<'AuditLogOut'>['status'], AuditBadgeMeta> = {
  success: { label: '成功 (success)', shortLabel: '成功', color: 'green' },
  denied: { label: '拒绝 (denied)', shortLabel: '拒绝', color: 'orange' },
  failed: { label: '失败 (failed)', shortLabel: '失败', color: 'red' },
}

const JSON_TOKEN_PATTERN =
  /"(?:\\.|[^"\\])*"(?=\s*:)|"(?:\\.|[^"\\])*"|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|\b(?:true|false|null)\b/g

function formatDetailJson(detail: Record<string, unknown> | undefined): string {
  try {
    return JSON.stringify(detail ?? {}, null, 2)
  } catch {
    return '{}'
  }
}

function renderHighlightedJson(formattedJson: string): ReactNode[] {
  const nodes: ReactNode[] = []
  let lastIndex = 0
  JSON_TOKEN_PATTERN.lastIndex = 0

  for (const match of formattedJson.matchAll(JSON_TOKEN_PATTERN)) {
    const token = match[0]
    const start = match.index ?? 0
    if (start > lastIndex) {
      nodes.push(formattedJson.slice(lastIndex, start))
    }

    const afterToken = formattedJson.slice(start + token.length)
    let tokenClass = 'text-amber-600 dark:text-amber-400'
    if (token.startsWith('"')) {
      tokenClass = /^\s*:/.test(afterToken)
        ? 'text-sky-600 dark:text-sky-400'
        : 'text-emerald-600 dark:text-emerald-400'
    } else if (token === 'true' || token === 'false' || token === 'null') {
      tokenClass = 'text-purple-600 dark:text-purple-400'
    }

    nodes.push(
      <span key={`tok-${start}`} className={tokenClass}>
        {token}
      </span>,
    )
    lastIndex = start + token.length
  }

  if (lastIndex < formattedJson.length) {
    nodes.push(formattedJson.slice(lastIndex))
  }
  return nodes
}

export interface AuditDetailDrawerProps {
  record: ApiSchema<'AuditLogOut'> | null
  onClose: () => void
}

/**
 * 不可篡改安全审计日志只读详情抽屉。
 * 展示单条审计事件的完整元信息与脱敏后的结构化 `detail_json`，严格只读不提供编辑或删除入口。
 */
export function AuditDetailDrawer({ record, onClose }: AuditDetailDrawerProps) {
  const { message } = App.useApp()

  const formattedJson = useMemo(() => formatDetailJson(record?.detail_json), [record?.detail_json])
  const highlightedJsonNodes = useMemo(() => renderHighlightedJson(formattedJson), [formattedJson])

  const handleCopy = async (value: string, label: string) => {
    const copied = await copyTextToClipboard(value)
    if (copied) {
      message.success(`已复制${label}`)
    } else {
      message.warning('当前环境不支持自动复制，请手动选择复制')
    }
  }

  const actorMeta = record ? AUDIT_ACTOR_TYPE_META[record.actor_type] : null
  const statusMeta = record ? AUDIT_STATUS_META[record.status] : null

  return (
    <Drawer
      open={record !== null}
      width={680}
      onClose={onClose}
      destroyOnHidden
      title={
        <div className="flex flex-wrap items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
          <span>安全审计日志详情</span>
          <Tag color="gold">只读快照</Tag>
        </div>
      }
    >
      {record ? (
        <div className="flex min-w-0 flex-col gap-4">
          <Alert
            type="info"
            showIcon
            message="不可篡改审计快照：数据库层已收回运行时账号更新与删除权限，当前仅支持只读核验与复制排查。"
          />

          <Descriptions column={1} size="small" bordered>
            <Descriptions.Item label="审计记录 ID">
              <div className="flex items-center justify-between gap-2">
                <span className="break-all font-mono text-xs text-[var(--sa-text)]">{record.id}</span>
                <Tooltip title="复制审计记录 ID">
                  <Button
                    type="text"
                    size="small"
                    icon={<Copy className="h-3.5 w-3.5" aria-hidden="true" />}
                    aria-label="复制审计记录 ID"
                    onClick={() => {
                      void handleCopy(record.id, '审计记录 ID')
                    }}
                  />
                </Tooltip>
              </div>
            </Descriptions.Item>

            <Descriptions.Item label="事件记录时间">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs tabular-nums text-[var(--sa-text)]">
                  {formatDateTime(record.created_at)}
                </span>
                <span className="font-mono text-[11px] text-[var(--sa-text-muted)]">({record.created_at})</span>
              </div>
            </Descriptions.Item>

            <Descriptions.Item label="操作主体">
              <div className="flex flex-col gap-1">
                <div className="flex flex-wrap items-center gap-2">
                  {actorMeta ? <Tag color={actorMeta.color}>{actorMeta.label}</Tag> : null}
                  <span className="text-xs font-medium text-[var(--sa-text)]">{record.actor_name || '—'}</span>
                </div>
                <div className="flex items-center justify-between gap-2 text-xs text-[var(--sa-text-muted)]">
                  <span className="break-all font-mono">主体 ID: {record.actor_id || '—'}</span>
                  {record.actor_id ? (
                    <Tooltip title="复制操作主体 ID">
                      <Button
                        type="text"
                        size="small"
                        icon={<Copy className="h-3.5 w-3.5" aria-hidden="true" />}
                        aria-label="复制操作主体 ID"
                        onClick={() => {
                          if (record.actor_id) {
                            void handleCopy(record.actor_id, '操作主体 ID')
                          }
                        }}
                      />
                    </Tooltip>
                  ) : null}
                </div>
              </div>
            </Descriptions.Item>

            <Descriptions.Item label="审计动作码">
              <div className="flex items-center justify-between gap-2">
                <span className="break-all font-mono text-xs font-medium text-[var(--sa-text)]">{record.action}</span>
                <Tooltip title="复制审计动作码">
                  <Button
                    type="text"
                    size="small"
                    icon={<Copy className="h-3.5 w-3.5" aria-hidden="true" />}
                    aria-label="复制审计动作码"
                    onClick={() => {
                      void handleCopy(record.action, '审计动作码')
                    }}
                  />
                </Tooltip>
              </div>
            </Descriptions.Item>

            <Descriptions.Item label="目标资源">
              <div className="flex flex-col gap-1">
                <span className="font-mono text-xs text-[var(--sa-text)]">类型: {record.resource_type || '—'}</span>
                <div className="flex items-center justify-between gap-2">
                  <span className="break-all font-mono text-xs text-[var(--sa-text-secondary)]">
                    标识: {record.resource_id || '—'}
                  </span>
                  {record.resource_id ? (
                    <Tooltip title="复制目标资源标识">
                      <Button
                        type="text"
                        size="small"
                        icon={<Copy className="h-3.5 w-3.5" aria-hidden="true" />}
                        aria-label="复制目标资源标识"
                        onClick={() => {
                          if (record.resource_id) {
                            void handleCopy(record.resource_id, '目标资源标识')
                          }
                        }}
                      />
                    </Tooltip>
                  ) : null}
                </div>
              </div>
            </Descriptions.Item>

            <Descriptions.Item label="执行状态">
              {statusMeta ? <Tag color={statusMeta.color}>{statusMeta.label}</Tag> : <Tag>{record.status}</Tag>}
            </Descriptions.Item>

            <Descriptions.Item label="来源 IP">
              <span className="font-mono text-xs tabular-nums text-[var(--sa-text)]">{record.ip_address || '—'}</span>
            </Descriptions.Item>

            <Descriptions.Item label="请求链路 ID (request_id)">
              {record.request_id ? (
                <div className="flex items-center justify-between gap-2">
                  <span className="break-all font-mono text-xs text-[var(--sa-text)]">{record.request_id}</span>
                  <Tooltip title="复制请求链路 ID">
                    <Button
                      type="text"
                      size="small"
                      icon={<Copy className="h-3.5 w-3.5" aria-hidden="true" />}
                      aria-label="复制请求链路 ID"
                      onClick={() => {
                        if (record.request_id) {
                          void handleCopy(record.request_id, '请求链路 ID')
                        }
                      }}
                    />
                  </Tooltip>
                </div>
              ) : (
                <span className="text-xs text-[var(--sa-text-muted)]">—</span>
              )}
            </Descriptions.Item>

            <Descriptions.Item label="客户端 User-Agent">
              <span className="break-all font-mono text-xs text-[var(--sa-text-secondary)]">
                {record.user_agent || '—'}
              </span>
            </Descriptions.Item>
          </Descriptions>

          <div className="flex min-w-0 flex-col overflow-hidden rounded-xl border border-[var(--sa-border)] bg-[var(--sa-surface-2)]">
            <div className="flex items-center justify-between gap-2 border-b border-[var(--sa-border)] px-3.5 py-2.5">
              <div className="flex items-center gap-2 text-xs font-medium text-[var(--sa-text)]">
                <FileJson className="h-3.5 w-3.5 text-[var(--sa-accent)]" aria-hidden="true" />
                <span>结构化详情 (detail_json)</span>
              </div>
              <Button
                size="small"
                icon={<Copy className="h-3.5 w-3.5" aria-hidden="true" />}
                onClick={() => {
                  void handleCopy(formattedJson, '详情 JSON')
                }}
              >
                复制 JSON
              </Button>
            </div>
            <pre
              data-testid="audit-detail-json"
              className="m-0 max-h-96 overflow-auto p-3.5 font-mono text-xs leading-relaxed text-[var(--sa-text)]"
            >
              <code>{highlightedJsonNodes}</code>
            </pre>
          </div>
        </div>
      ) : null}
    </Drawer>
  )
}
