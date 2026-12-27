import { useQuery } from '@tanstack/react-query'
import { Alert, App, Avatar, Button, Descriptions, Drawer, Skeleton, Tag, Tooltip } from 'antd'
import { Award, Bot, Coins, Copy, MessageSquare, Sparkles, UserRound } from 'lucide-react'
import { fetchAdminCUserDetail } from '@/services/adminOpsApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatDateTime, formatInteger, shortUuid } from '@/utils/format'

type CUserStatus = ApiSchema<'CUserStatus'>

export interface CUserDetailDrawerProps {
  userId: string | null
  onClose: () => void
}

const STATUS_BADGE_MAP: Record<CUserStatus, { label: string; color: string }> = {
  active: { label: '正常', color: 'success' },
  disabled: { label: '已封禁', color: 'error' },
  deleted: { label: '已注销', color: 'default' },
}

/**
 * C 端用户完整档案只读抽屉。
 * 展示用户基础资料、双币钱包余额、创作与会话统计、邀请关系、已解锁勋章及个人简介。
 */
export function CUserDetailDrawer({ userId, onClose }: CUserDetailDrawerProps) {
  const { message } = App.useApp()

  const detailQuery = useQuery({
    queryKey: queryKeys.cUserDetail(userId ?? ''),
    queryFn: ({ signal }) => fetchAdminCUserDetail(userId ?? '', signal),
    enabled: Boolean(userId),
  })

  const handleCopy = async (value: string, label: string) => {
    const copied = await copyTextToClipboard(value)
    if (copied) {
      message.success(`已复制${label}`)
    } else {
      message.warning('当前环境不支持自动复制，请手动选择复制')
    }
  }

  const detail = detailQuery.data
  const statusMeta = detail ? STATUS_BADGE_MAP[detail.status] : null

  return (
    <Drawer open={Boolean(userId)} title="C 端用户完整档案" width={680} onClose={onClose} destroyOnHidden>
      {detailQuery.isPending ? (
        <div className="flex flex-col gap-4">
          <Skeleton avatar active paragraph={{ rows: 4 }} />
          <Skeleton active paragraph={{ rows: 6 }} />
        </div>
      ) : detailQuery.isError ? (
        <Alert
          type="error"
          showIcon
          message="加载用户完整档案失败"
          description={extractErrorMessage(detailQuery.error, '请稍后重试或核对管理权限')}
          action={
            <Button
              size="small"
              onClick={() => {
                void detailQuery.refetch()
              }}
            >
              重试
            </Button>
          }
        />
      ) : detail ? (
        <div className="flex flex-col gap-5">
          <div className="sa-card flex flex-wrap items-center justify-between gap-4 p-4">
            <div className="flex min-w-0 items-center gap-3">
              <Avatar
                size={48}
                src={detail.avatar_url || undefined}
                icon={<UserRound className="h-5 w-5" aria-hidden="true" />}
              />
              <div className="flex min-w-0 flex-col gap-0.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="truncate text-sm font-semibold text-[var(--sa-text)]">
                    {detail.username || detail.email}
                  </span>
                  {statusMeta ? <Tag color={statusMeta.color}>{statusMeta.label}</Tag> : null}
                  <Tag color={detail.vip_level > 0 ? 'gold' : 'default'}>VIP {detail.vip_level}</Tag>
                </div>
                <span className="truncate font-mono text-xs text-[var(--sa-text-secondary)]">{detail.email}</span>
              </div>
            </div>

            <div className="flex items-center gap-1 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-2.5 py-1 text-xs">
              <span className="text-[var(--sa-text-muted)]">邀请码</span>
              <span className="font-mono font-semibold text-[var(--sa-text)]">{detail.invite_code}</span>
              <Button
                type="text"
                size="small"
                icon={<Copy className="h-3 w-3" aria-hidden="true" />}
                aria-label="复制用户邀请码"
                onClick={() => {
                  void handleCopy(detail.invite_code, '邀请码')
                }}
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="sa-card flex flex-col gap-1 p-3">
              <span className="flex items-center gap-1.5 text-[11px] text-[var(--sa-text-muted)]">
                <Coins className="h-3.5 w-3.5 text-[var(--sa-accent)]" aria-hidden="true" />
                星元余额
              </span>
              <span className="font-mono text-lg font-semibold tabular-nums text-[var(--sa-text)]">
                {formatInteger(detail.star_coins)}
              </span>
            </div>
            <div className="sa-card flex flex-col gap-1 p-3">
              <span className="flex items-center gap-1.5 text-[11px] text-[var(--sa-text-muted)]">
                <Sparkles className="h-3.5 w-3.5 text-purple-500" aria-hidden="true" />
                月华余额
              </span>
              <span className="font-mono text-lg font-semibold tabular-nums text-[var(--sa-text)]">
                {formatInteger(detail.moon_gems)}
              </span>
            </div>
            <div className="sa-card flex flex-col gap-1 p-3">
              <span className="flex items-center gap-1.5 text-[11px] text-[var(--sa-text-muted)]">
                <Bot className="h-3.5 w-3.5 text-sky-500" aria-hidden="true" />
                创作角色卡数
              </span>
              <span className="font-mono text-lg font-semibold tabular-nums text-[var(--sa-text)]">
                {formatInteger(detail.character_count)}
              </span>
            </div>
            <div className="sa-card flex flex-col gap-1 p-3">
              <span className="flex items-center gap-1.5 text-[11px] text-[var(--sa-text-muted)]">
                <MessageSquare className="h-3.5 w-3.5 text-emerald-500" aria-hidden="true" />
                累计对话会话数
              </span>
              <span className="font-mono text-lg font-semibold tabular-nums text-[var(--sa-text)]">
                {formatInteger(detail.chat_session_count)}
              </span>
            </div>
          </div>

          <Descriptions column={2} size="small" bordered>
            <Descriptions.Item label="用户 UUID" span={2}>
              <div className="flex items-center justify-between gap-2">
                <span className="break-all font-mono text-xs">{detail.id}</span>
                <Button
                  type="text"
                  size="small"
                  icon={<Copy className="h-3.5 w-3.5" aria-hidden="true" />}
                  aria-label="复制用户完整 UUID"
                  onClick={() => {
                    void handleCopy(detail.id, '用户 UUID')
                  }}
                />
              </div>
            </Descriptions.Item>
            <Descriptions.Item label="玩家等级 / XP">
              <span className="font-mono text-xs tabular-nums">
                Lv.{detail.player_level}（{formatInteger(detail.player_xp)} XP）
              </span>
            </Descriptions.Item>
            <Descriptions.Item label="创作者等级 / XP">
              <span className="font-mono text-xs tabular-nums">
                Lv.{detail.creator_level}（{formatInteger(detail.creator_xp)} XP）
              </span>
            </Descriptions.Item>
            <Descriptions.Item label="令牌版本号">
              <span className="font-mono text-xs tabular-nums">v{detail.token_version}</span>
            </Descriptions.Item>
            <Descriptions.Item label="钱包版本号">
              <span className="font-mono text-xs tabular-nums">v{detail.wallet_version}</span>
            </Descriptions.Item>
            <Descriptions.Item label="邀请人 UUID" span={2}>
              {detail.invited_by_id ? (
                <div className="flex items-center justify-between gap-2">
                  <Tooltip title={detail.invited_by_id}>
                    <span className="font-mono text-xs">{shortUuid(detail.invited_by_id)}</span>
                  </Tooltip>
                  <Button
                    type="text"
                    size="small"
                    icon={<Copy className="h-3.5 w-3.5" aria-hidden="true" />}
                    aria-label="复制邀请人 UUID"
                    onClick={() => {
                      void handleCopy(detail.invited_by_id ?? '', '邀请人 UUID')
                    }}
                  />
                </div>
              ) : (
                <span className="text-xs text-[var(--sa-text-muted)]">自然注册（无邀请人）</span>
              )}
            </Descriptions.Item>
            <Descriptions.Item label="注册时间">
              <span className="font-mono text-xs tabular-nums">{formatDateTime(detail.created_at)}</span>
            </Descriptions.Item>
            <Descriptions.Item label="最近更新">
              <span className="font-mono text-xs tabular-nums">{formatDateTime(detail.updated_at)}</span>
            </Descriptions.Item>
          </Descriptions>

          <section className="sa-card flex flex-col gap-2.5 p-4">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--sa-text)]">
              <Award className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
              <span>已解锁勋章</span>
            </div>
            {detail.badges && detail.badges.length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {detail.badges.map((badge) => (
                  <Tag key={badge} color="gold">
                    {badge}
                  </Tag>
                ))}
              </div>
            ) : (
              <span className="text-xs text-[var(--sa-text-muted)]">暂无已解锁勋章</span>
            )}
          </section>

          <section className="sa-card flex flex-col gap-2 p-4">
            <h3 className="m-0 text-xs font-semibold text-[var(--sa-text)]">个人简介</h3>
            <pre className="m-0 whitespace-pre-wrap break-words rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] p-3 font-sans text-xs text-[var(--sa-text-secondary)]">
              {detail.bio?.trim() ? detail.bio : '该用户暂未填写个人简介'}
            </pre>
          </section>
        </div>
      ) : null}
    </Drawer>
  )
}
