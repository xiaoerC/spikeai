import { useQuery } from '@tanstack/react-query'
import { Alert, App, Button, Collapse, Drawer, Empty, Select, Skeleton, Tag, Tooltip } from 'antd'
import { Bot, Brain, Coins, Copy, GitBranch, Layers, ShieldCheck, Sparkles, Terminal, User } from 'lucide-react'
import { useMemo, useState } from 'react'
import { fetchAdminChatTranscript } from '@/services/adminOpsApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatDateTime, formatInteger, shortUuid } from '@/utils/format'

type ChatMessage = ApiSchema<'AdminChatMessageOut'>
type StoryBranch = ApiSchema<'AdminStoryBranchOut'>

export interface ChatTranscriptDrawerProps {
  sessionId: string | null
  onClose: () => void
}

const ROLE_META_MAP: Record<ChatMessage['role'], { label: string; color: string }> = {
  system: { label: '系统', color: 'purple' },
  user: { label: '用户', color: 'blue' },
  assistant: { label: '助手', color: 'gold' },
}

const MESSAGE_STATUS_META: Record<ChatMessage['status'], { label: string; color: string }> = {
  streaming: { label: '流式中', color: 'processing' },
  completed: { label: '已完成', color: 'success' },
  aborted: { label: '已中止', color: 'warning' },
  failed: { label: '失败', color: 'error' },
}

function buildBranchOptionLabel(branch: StoryBranch, activeBranchId?: string | null): string {
  const flags: string[] = []
  if (branch.is_default) flags.push('默认')
  if (activeBranchId && branch.id === activeBranchId) flags.push('当前活跃')
  if (branch.status === 'archived') flags.push('已归档')
  const suffix = flags.length > 0 ? ` [${flags.join(' · ')}]` : ''
  return `${branch.name}${suffix} · ${formatInteger(branch.message_count)} 条`
}

function formatTraceJson(trace: Record<string, unknown>): string {
  try {
    return JSON.stringify(trace, null, 2)
  } catch {
    return '{}'
  }
}

/**
 * 分支感知只读对话审计抽屉。
 * 支持切换任意剧情分支并回放 DAG 有序消息、Token 与计费汇总、可折叠思考链与上下文追踪 JSON；
 * 严格保持只读取证语义，不提供任何编辑或删除消息操作。
 */
export function ChatTranscriptDrawer({ sessionId, onClose }: ChatTranscriptDrawerProps) {
  const { message } = App.useApp()
  const [branchSelection, setBranchSelection] = useState<{ sessionId: string; branchId: string } | null>(null)
  const selectedBranchId = sessionId && branchSelection?.sessionId === sessionId ? branchSelection.branchId : undefined

  const transcriptQuery = useQuery({
    queryKey: queryKeys.chatTranscript(sessionId ?? '', selectedBranchId),
    queryFn: ({ signal }) => fetchAdminChatTranscript(sessionId ?? '', selectedBranchId, signal),
    enabled: Boolean(sessionId),
  })

  const transcript = transcriptQuery.data

  const effectiveBranchId =
    selectedBranchId ?? transcript?.selected_branch_id ?? transcript?.active_branch_id ?? undefined

  const branchOptions = useMemo(() => {
    const list = transcript?.branches ?? []
    return list.map((branch) => ({
      value: branch.id,
      label: buildBranchOptionLabel(branch, transcript?.active_branch_id),
    }))
  }, [transcript?.branches, transcript?.active_branch_id])

  const handleCopy = async (text: string, label: string) => {
    const copied = await copyTextToClipboard(text)
    if (copied) {
      message.success(`已复制${label}`)
    } else {
      message.warning('当前环境不支持自动复制，请手动选择复制')
    }
  }

  return (
    <Drawer
      open={Boolean(sessionId)}
      title={
        <div className="flex flex-wrap items-center gap-2">
          <GitBranch className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
          <span>分支感知只读对话审计</span>
          <Tag color="blue" icon={<ShieldCheck className="mr-1 inline h-3 w-3" aria-hidden="true" />}>
            只读取证
          </Tag>
        </div>
      }
      width={840}
      onClose={onClose}
      destroyOnHidden
    >
      {transcriptQuery.isPending ? (
        <div className="flex flex-col gap-4">
          <Skeleton active paragraph={{ rows: 3 }} />
          <Skeleton active paragraph={{ rows: 6 }} />
        </div>
      ) : transcriptQuery.isError ? (
        <Alert
          type="error"
          showIcon
          message="加载分支对话审计记录失败"
          description={extractErrorMessage(transcriptQuery.error, '请稍后重试或核对对话只读审计权限')}
          action={
            <Button
              size="small"
              onClick={() => {
                void transcriptQuery.refetch()
              }}
            >
              重试
            </Button>
          }
        />
      ) : transcript ? (
        <div className="flex flex-col gap-4">
          <section className="sa-card flex flex-col gap-3 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex min-w-0 flex-wrap items-center gap-2">
                <h3 className="m-0 truncate text-sm font-semibold text-[var(--sa-text)]">
                  {transcript.title || '未命名会话'}
                </h3>
                {transcript.is_archived ? <Tag color="default">已归档</Tag> : <Tag color="processing">活跃</Tag>}
              </div>
              <div className="flex items-center gap-1 text-xs text-[var(--sa-text-muted)]">
                <Tooltip title={transcript.session_id}>
                  <span className="font-mono">{shortUuid(transcript.session_id)}</span>
                </Tooltip>
                <Button
                  type="text"
                  size="small"
                  icon={<Copy className="h-3 w-3" aria-hidden="true" />}
                  aria-label="复制会话完整 UUID"
                  onClick={() => {
                    void handleCopy(transcript.session_id, '会话 UUID')
                  }}
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[var(--sa-text-secondary)]">
              <span>
                用户：{transcript.username || transcript.user_email || shortUuid(transcript.user_id)}
                {transcript.username && transcript.user_email ? ` (${transcript.user_email})` : ''}
              </span>
              <span>角色卡：{transcript.character_name || shortUuid(transcript.character_id)}</span>
            </div>

            <div className="flex flex-col gap-1.5">
              <label htmlFor="chat-audit-branch-select" className="text-xs font-medium text-[var(--sa-text)]">
                剧情分支视图（共 {formatInteger(branchOptions.length)} 条分支）
              </label>
              <Select
                id="chat-audit-branch-select"
                aria-label="选择剧情分支"
                className="w-full"
                value={effectiveBranchId}
                options={branchOptions}
                loading={transcriptQuery.isFetching}
                placeholder="暂无可选分支"
                disabled={branchOptions.length === 0}
                onChange={(nextBranchId: string) => {
                  if (sessionId) {
                    setBranchSelection({ sessionId, branchId: nextBranchId })
                  }
                }}
              />
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-1 tabular-nums">
              <Tag color="geekblue">总输入 Token：{formatInteger(transcript.total_input_tokens)}</Tag>
              <Tag color="cyan">总输出 Token：{formatInteger(transcript.total_output_tokens)}</Tag>
              <Tag color="gold" icon={<Coins className="mr-1 inline h-3 w-3" aria-hidden="true" />}>
                总消耗星元：{formatInteger(transcript.total_charged_star)}
              </Tag>
              <Tag color="purple" icon={<Sparkles className="mr-1 inline h-3 w-3" aria-hidden="true" />}>
                总消耗月华：{formatInteger(transcript.total_charged_moon)}
              </Tag>
            </div>
          </section>

          <section className="flex flex-col gap-3">
            {!transcript.messages || transcript.messages.length === 0 ? (
              <div className="sa-card p-8">
                <Empty description="当前分支暂无对话消息记录" />
              </div>
            ) : (
              transcript.messages.map((msg, index) => {
                const roleMeta = ROLE_META_MAP[msg.role]
                const statusMeta = MESSAGE_STATUS_META[msg.status]
                const hasThinking = Boolean(msg.thinking_content && msg.thinking_content.trim().length > 0)
                const traceObj = msg.context_trace_json
                const hasTrace = Boolean(traceObj && Object.keys(traceObj).length > 0)
                const hasBilling = Boolean(msg.charged_amount && msg.charged_amount > 0)
                const currencyLabel = msg.charged_currency === 'moon' ? '月华' : '星元'

                return (
                  <article
                    key={msg.id}
                    className="sa-card flex min-w-0 flex-col gap-2.5 p-4"
                    data-testid={`transcript-message-${msg.id}`}
                  >
                    <header className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--sa-border)] pb-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono text-[11px] tabular-nums text-[var(--sa-text-muted)]">
                          #{index + 1}
                        </span>
                        <Tag
                          color={roleMeta.color}
                          icon={
                            msg.role === 'user' ? (
                              <User className="mr-1 inline h-3 w-3" aria-hidden="true" />
                            ) : msg.role === 'assistant' ? (
                              <Bot className="mr-1 inline h-3 w-3" aria-hidden="true" />
                            ) : (
                              <Terminal className="mr-1 inline h-3 w-3" aria-hidden="true" />
                            )
                          }
                        >
                          {roleMeta.label}
                        </Tag>
                        <Tag color={statusMeta.color}>{statusMeta.label}</Tag>
                        {msg.model_key ? <Tag>{msg.model_key}</Tag> : null}
                        {msg.finish_reason ? <Tag color="default">结束：{msg.finish_reason}</Tag> : null}
                      </div>

                      <div className="flex items-center gap-1.5">
                        <span className="font-mono text-[11px] tabular-nums text-[var(--sa-text-muted)]">
                          {formatDateTime(msg.created_at)}
                        </span>
                        <Tooltip title={`复制消息 ID (${msg.id})`}>
                          <Button
                            type="text"
                            size="small"
                            icon={<Copy className="h-3 w-3" aria-hidden="true" />}
                            aria-label={`复制消息 ID ${msg.id}`}
                            onClick={() => {
                              void handleCopy(msg.id, '消息 UUID')
                            }}
                          />
                        </Tooltip>
                      </div>
                    </header>

                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[11px] tabular-nums text-[var(--sa-text-muted)]">
                      <span>
                        Token：入 {formatInteger(msg.input_tokens)} / 出 {formatInteger(msg.output_tokens)}
                      </span>
                      <span>计费：{hasBilling ? `${formatInteger(msg.charged_amount)} ${currencyLabel}` : '0'}</span>
                      {msg.run_id ? <span className="truncate">Run: {msg.run_id}</span> : null}
                    </div>

                    {hasThinking ? (
                      <Collapse
                        size="small"
                        items={[
                          {
                            key: 'thinking',
                            label: (
                              <span className="flex items-center gap-1.5 text-xs font-medium text-[var(--sa-text-secondary)]">
                                <Brain className="h-3.5 w-3.5 text-[var(--sa-accent)]" aria-hidden="true" />
                                思考链 (thinking_content)
                              </span>
                            ),
                            children: (
                              <pre className="m-0 max-h-60 overflow-auto whitespace-pre-wrap break-words font-mono text-xs text-[var(--sa-text-secondary)]">
                                {msg.thinking_content}
                              </pre>
                            ),
                          },
                        ]}
                      />
                    ) : null}

                    <pre className="m-0 whitespace-pre-wrap break-words rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] p-3 font-sans text-xs leading-relaxed text-[var(--sa-text)]">
                      {msg.content && msg.content.length > 0 ? msg.content : '（空消息内容）'}
                    </pre>

                    {hasTrace && traceObj ? (
                      <Collapse
                        size="small"
                        items={[
                          {
                            key: 'trace',
                            label: (
                              <span className="flex items-center gap-1.5 text-xs font-medium text-[var(--sa-text-secondary)]">
                                <Layers className="h-3.5 w-3.5 text-sky-500" aria-hidden="true" />
                                上下文追踪 (context_trace_json)
                              </span>
                            ),
                            children: (
                              <pre className="m-0 max-h-64 overflow-auto whitespace-pre-wrap break-words font-mono text-[11px] text-[var(--sa-text-secondary)]">
                                {formatTraceJson(traceObj)}
                              </pre>
                            ),
                          },
                        ]}
                      />
                    ) : null}
                  </article>
                )
              })
            )}
          </section>
        </div>
      ) : null}
    </Drawer>
  )
}
