import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Alert, App, Button, Descriptions, Drawer, Form, Input, Radio, Skeleton, Tag } from 'antd'
import { Copy, Lock, ShieldAlert, ShieldCheck } from 'lucide-react'
import { useEffect } from 'react'
import { PermissionGuard } from '@/components/auth/PermissionGuard'
import { fetchAdminCharacterDetail, reviewAdminCharacter } from '@/services/adminOpsApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { copyTextToClipboard, formatDateTime, formatInteger, shortUuid } from '@/utils/format'

type CharacterStatus = ApiSchema<'CharacterStatus'>
type ReviewAction = ApiSchema<'AdminCharacterReviewRequest'>['action']

interface ReviewFormValues {
  action: ReviewAction
  review_note: string
}

export interface CharacterReviewDrawerProps {
  characterId: string | null
  onClose: () => void
  onReviewed: (result: ApiSchema<'AdminCharacterReviewOut'>) => void
}

const STATUS_BADGE_MAP: Record<CharacterStatus, { label: string; color: string }> = {
  draft: { label: '草稿 / 待审', color: 'gold' },
  published: { label: '已上架', color: 'success' },
  private: { label: '私密', color: 'default' },
  banned: { label: '已封禁', color: 'error' },
  deleted: { label: '已删除', color: 'default' },
}

const REVIEW_ACTION_META: Record<ReviewAction, { label: string; summary: string; danger: boolean }> = {
  approve: {
    label: '审核通过（公开上架）',
    summary: '将角色卡置为已上架状态并对 C 端广场公开展示',
    danger: false,
  },
  ban: {
    label: '封禁下架',
    summary: '立即下架封禁角色卡，创作者不可自助恢复，仅后台管理员可再次处置',
    danger: true,
  },
  restore_draft: {
    label: '退回草稿',
    summary: '将角色卡退回草稿态，由创作者按审核说明修改后重新提交',
    danger: false,
  },
}

interface PlainTextFieldProps {
  label: string
  value?: string | null
  emptyText?: string
  isCode?: boolean
}

/** 严格纯文本转义展示块，杜绝角色卡投稿内容或 HTML 片段在审阅态执行脚本。 */
function PlainTextField({ label, value, emptyText = '（未填写）', isCode = false }: PlainTextFieldProps) {
  const hasContent = Boolean(value && value.length > 0)
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-[var(--sa-text)]">{label}</span>
        {isCode ? <Tag color="orange">纯文本源码转义视图</Tag> : null}
      </div>
      <pre className="m-0 max-h-56 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] p-3 font-mono text-xs text-[var(--sa-text-secondary)]">
        {hasContent ? value : emptyText}
      </pre>
    </div>
  )
}

/**
 * 角色卡全量内容审阅与合规处置抽屉。
 * 人设、开场白、系统提示词与 `prologue_html` 一律以纯文本 `<pre>` 转义展示，严禁注入 HTML；
 * 审核动作受 `admin:character:review` 权限守卫保护，并要求必填审核说明与二次确认。
 */
export function CharacterReviewDrawer({ characterId, onClose, onReviewed }: CharacterReviewDrawerProps) {
  const { message, modal } = App.useApp()
  const queryClient = useQueryClient()
  const [form] = Form.useForm<ReviewFormValues>()
  const watchedAction = Form.useWatch('action', form) ?? 'approve'

  const detailQuery = useQuery({
    queryKey: queryKeys.characterDetail(characterId ?? ''),
    queryFn: ({ signal }) => fetchAdminCharacterDetail(characterId ?? '', signal),
    enabled: Boolean(characterId),
  })

  const reviewMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: ApiSchema<'AdminCharacterReviewRequest'> }) =>
      reviewAdminCharacter(id, payload),
  })

  useEffect(() => {
    if (characterId) {
      form.setFieldsValue({
        action: 'approve',
        review_note: '',
      })
    }
  }, [characterId, form])

  const handleCopy = async (text: string, label: string) => {
    const copied = await copyTextToClipboard(text)
    if (copied) {
      message.success(`已复制${label}`)
    } else {
      message.warning('当前环境不支持自动复制，请手动选择复制')
    }
  }

  const executeReview = async (targetId: string, payload: ApiSchema<'AdminCharacterReviewRequest'>) => {
    try {
      const result = await reviewMutation.mutateAsync({ id: targetId, payload })
      message.success(`角色卡「${result.name}」审核完成，当前状态：${STATUS_BADGE_MAP[result.status].label}`)
      form.resetFields()
      void queryClient.invalidateQueries({ queryKey: queryKeys.characterDetail(targetId) })
      onReviewed(result)
      onClose()
    } catch (err) {
      message.error(extractErrorMessage(err, '角色卡审核提交失败，请核对权限与状态后重试'))
    }
  }

  const handleFormFinish = (values: ReviewFormValues) => {
    const detail = detailQuery.data
    if (!detail) return
    const cleanedNote = values.review_note.trim()
    const actionMeta = REVIEW_ACTION_META[values.action]
    const openConfirmDialog = modal.confirm

    openConfirmDialog({
      title: `确认执行：${actionMeta.label}`,
      okText: '确认提交审核',
      cancelText: '返回检查',
      okButtonProps: { danger: actionMeta.danger },
      content: (
        <div className="flex flex-col gap-2.5 pt-2 text-xs text-[var(--sa-text)]">
          <div className="flex items-center justify-between gap-2 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-3 py-2">
            <span className="text-[var(--sa-text-muted)]">角色卡</span>
            <span className="truncate font-semibold">{detail.name}</span>
          </div>
          <div className="rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-3 py-2 text-[var(--sa-text-secondary)]">
            {actionMeta.summary}
          </div>
          <div className="flex flex-col gap-1 rounded-lg border border-[var(--sa-border)] bg-[var(--sa-surface-2)] px-3 py-2">
            <span className="text-[var(--sa-text-muted)]">审核结论说明</span>
            <span className="break-words">{cleanedNote}</span>
          </div>
        </div>
      ),
      onOk: async () => {
        await executeReview(detail.id, {
          action: values.action,
          review_note: cleanedNote,
        })
      },
    })
  }

  const detail = detailQuery.data
  const statusMeta = detail ? STATUS_BADGE_MAP[detail.status] : null
  const metrics = detail?.metrics
  const ratingAverage =
    metrics?.rating_count && metrics.rating_count > 0 && metrics.rating_sum !== undefined
      ? (metrics.rating_sum / metrics.rating_count).toFixed(2)
      : '—'

  return (
    <Drawer
      open={Boolean(characterId)}
      title="角色卡内容安全审阅"
      width={780}
      maskClosable={!reviewMutation.isPending}
      closable={!reviewMutation.isPending}
      onClose={onClose}
      destroyOnHidden
    >
      {detailQuery.isPending ? (
        <div className="flex flex-col gap-4">
          <Skeleton active paragraph={{ rows: 5 }} />
          <Skeleton active paragraph={{ rows: 8 }} />
        </div>
      ) : detailQuery.isError ? (
        <Alert
          type="error"
          showIcon
          message="加载角色卡详情失败"
          description={extractErrorMessage(detailQuery.error, '请稍后重试或检查审核查询权限')}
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
          <Alert
            type="info"
            showIcon
            message="安全审阅声明：本抽屉内所有角色人设、开场白、系统提示词及序言 HTML 均严格以纯文本转义渲染，不会执行任何脚本或外链。"
          />

          <section className="sa-card flex flex-col gap-3 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="m-0 text-sm font-semibold text-[var(--sa-text)]">{detail.name}</h3>
                {statusMeta ? <Tag color={statusMeta.color}>{statusMeta.label}</Tag> : null}
                <Tag>{detail.category}</Tag>
                {detail.is_nsfw ? <Tag color="magenta">NSFW</Tag> : <Tag color="blue">常规</Tag>}
                <Tag color={detail.spec_version === 'v3' ? 'purple' : 'geekblue'}>
                  ST {detail.spec_version.toUpperCase()}
                </Tag>
              </div>
              <span className="font-mono text-xs text-[var(--sa-text-muted)]">
                v{detail.character_version || '1.0.0'}
              </span>
            </div>

            {detail.tags && detail.tags.length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {detail.tags.map((tag) => (
                  <Tag key={tag}>{tag}</Tag>
                ))}
              </div>
            ) : null}

            <Descriptions column={2} size="small" bordered>
              <Descriptions.Item label="角色卡 UUID" span={2}>
                <div className="flex items-center justify-between gap-2">
                  <span className="break-all font-mono text-xs">{detail.id}</span>
                  <Button
                    type="text"
                    size="small"
                    icon={<Copy className="h-3.5 w-3.5" aria-hidden="true" />}
                    aria-label="复制角色卡完整 UUID"
                    onClick={() => {
                      void handleCopy(detail.id, '角色卡 UUID')
                    }}
                  />
                </div>
              </Descriptions.Item>
              <Descriptions.Item label="创作者" span={2}>
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-xs">
                    {detail.creator_username || detail.creator_email || shortUuid(detail.creator_id)}
                    {detail.creator_username && detail.creator_email ? ` (${detail.creator_email})` : ''}
                  </span>
                  <Button
                    type="text"
                    size="small"
                    icon={<Copy className="h-3.5 w-3.5" aria-hidden="true" />}
                    aria-label="复制创作者 UUID"
                    onClick={() => {
                      void handleCopy(detail.creator_id, '创作者 UUID')
                    }}
                  />
                </div>
              </Descriptions.Item>
              <Descriptions.Item label="一句话简介" span={2}>
                <span className="break-words text-xs">{detail.tagline || '—'}</span>
              </Descriptions.Item>
              <Descriptions.Item label="当前审核备注" span={2}>
                <span className="break-words text-xs">{detail.review_note || '—'}</span>
              </Descriptions.Item>
              <Descriptions.Item label="首次上架时间">
                <span className="font-mono text-xs tabular-nums">{formatDateTime(detail.published_at)}</span>
              </Descriptions.Item>
              <Descriptions.Item label="最近更新时间">
                <span className="font-mono text-xs tabular-nums">{formatDateTime(detail.updated_at)}</span>
              </Descriptions.Item>
              {detail.source_card_sha256 ? (
                <Descriptions.Item label="源卡 SHA-256" span={2}>
                  <span className="break-all font-mono text-[11px]">{detail.source_card_sha256}</span>
                </Descriptions.Item>
              ) : null}
            </Descriptions>
          </section>

          <section className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            <div className="sa-card flex flex-col gap-0.5 p-3">
              <span className="text-[11px] text-[var(--sa-text-muted)]">浏览 / 会话</span>
              <span className="font-mono text-xs font-semibold tabular-nums text-[var(--sa-text)]">
                {formatInteger(metrics?.view_count)} / {formatInteger(metrics?.chat_count ?? detail.chat_count)}
              </span>
            </div>
            <div className="sa-card flex flex-col gap-0.5 p-3">
              <span className="text-[11px] text-[var(--sa-text-muted)]">消息 / 评论</span>
              <span className="font-mono text-xs font-semibold tabular-nums text-[var(--sa-text)]">
                {formatInteger(metrics?.message_count ?? detail.message_count)} /{' '}
                {formatInteger(metrics?.comment_count)}
              </span>
            </div>
            <div className="sa-card flex flex-col gap-0.5 p-3">
              <span className="text-[11px] text-[var(--sa-text-muted)]">点赞 / 收藏</span>
              <span className="font-mono text-xs font-semibold tabular-nums text-[var(--sa-text)]">
                {formatInteger(metrics?.like_count ?? detail.like_count)} /{' '}
                {formatInteger(metrics?.favorite_count ?? detail.favorite_count)}
              </span>
            </div>
            <div className="sa-card flex flex-col gap-0.5 p-3">
              <span className="text-[11px] text-[var(--sa-text-muted)]">均分 / 获赏星元</span>
              <span className="font-mono text-xs font-semibold tabular-nums text-[var(--sa-text)]">
                {ratingAverage} / {formatInteger(metrics?.tip_total_coins)}
              </span>
            </div>
          </section>

          <section className="sa-card flex flex-col gap-4 p-4">
            <h3 className="m-0 text-xs font-semibold text-[var(--sa-text)]">角色卡全文内容审阅（纯文本转义）</h3>
            <PlainTextField label="角色人设描述 (description)" value={detail.description} />
            <PlainTextField label="性格摘要 (personality)" value={detail.personality} />
            <PlainTextField label="场景与世界观 (scenario)" value={detail.scenario} />
            <PlainTextField label="首条开场白 (first_message)" value={detail.first_message} />
            {detail.alternate_greetings && detail.alternate_greetings.length > 0 ? (
              <PlainTextField
                label={`备用开场白 (alternate_greetings · ${detail.alternate_greetings.length} 条)`}
                value={detail.alternate_greetings.map((item, idx) => `[#${idx + 1}]\n${item}`).join('\n\n---\n\n')}
              />
            ) : null}
            <PlainTextField label="示例对话 (example_dialogues)" value={detail.example_dialogues} />
            <PlainTextField label="系统提示词 (system_prompt)" value={detail.system_prompt} />
            <PlainTextField label="尾部追加指令 (post_history_instructions)" value={detail.post_history_instructions} />
            <PlainTextField label="创作者备注 (creator_notes)" value={detail.creator_notes} />
            <PlainTextField label="序言 HTML 源码 (prologue_html)" value={detail.prologue_html} isCode />
          </section>

          <PermissionGuard
            code="admin:character:review"
            fallback={
              <Alert
                type="warning"
                showIcon
                icon={<Lock className="h-4 w-4" aria-hidden="true" />}
                message="当前账号仅有角色卡只读审阅权限，无权提交审核结论（缺少 admin:character:review）。"
              />
            }
          >
            <section className="sa-card flex flex-col gap-3 p-4">
              <div className="flex items-center gap-2 text-xs font-semibold text-[var(--sa-text)]">
                {watchedAction === 'ban' ? (
                  <ShieldAlert className="h-4 w-4 text-rose-500" aria-hidden="true" />
                ) : (
                  <ShieldCheck className="h-4 w-4 text-[var(--sa-accent)]" aria-hidden="true" />
                )}
                <span>提交内容审核结论</span>
              </div>

              <Form<ReviewFormValues>
                form={form}
                layout="vertical"
                initialValues={{ action: 'approve', review_note: '' }}
                disabled={reviewMutation.isPending}
                onFinish={handleFormFinish}
              >
                <Form.Item label="审核动作" name="action" rules={[{ required: true, message: '请选择审核动作' }]}>
                  <Radio.Group optionType="button" buttonStyle="solid">
                    <Radio value="approve">审核通过</Radio>
                    <Radio value="ban">封禁下架</Radio>
                    <Radio value="restore_draft">退回草稿</Radio>
                  </Radio.Group>
                </Form.Item>

                <Form.Item
                  label="审核结论说明（必填）"
                  name="review_note"
                  rules={[
                    { required: true, message: '请填写审核结论说明' },
                    {
                      validator(_, value: string | undefined) {
                        const cleaned = (value ?? '').trim()
                        if (cleaned.length < 1) {
                          return Promise.reject(new Error('审核结论说明不能为空白字符'))
                        }
                        if (cleaned.length > 500) {
                          return Promise.reject(new Error('审核结论说明不能超过 500 个字符'))
                        }
                        return Promise.resolve()
                      },
                    },
                  ]}
                >
                  <Input.TextArea
                    rows={3}
                    maxLength={500}
                    showCount
                    placeholder="请明确填写通过依据、封禁违规条款或退回修改建议（将落入审计日志）"
                  />
                </Form.Item>

                <div className="flex items-center justify-end gap-2">
                  <Button onClick={onClose} disabled={reviewMutation.isPending}>
                    取消
                  </Button>
                  <Button
                    type="primary"
                    htmlType="submit"
                    danger={watchedAction === 'ban'}
                    loading={reviewMutation.isPending}
                  >
                    提交审核结论
                  </Button>
                </div>
              </Form>
            </section>
          </PermissionGuard>
        </div>
      ) : null}
    </Drawer>
  )
}
