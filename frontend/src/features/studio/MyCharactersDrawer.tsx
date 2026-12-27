import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, EyeOff, FileEdit, Globe, Layers, PencilLine, RefreshCw, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { AdaptiveSheet } from '@/components/primitives/AdaptiveSheet'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton } from '@/components/primitives/Card'
import { ConfirmDialog } from '@/components/primitives/ConfirmDialog'
import {
  CHARACTER_STATUS_META,
  type CharacterStatus,
  type CreatorEditableStatus,
  getCategoryLabel,
} from '@/features/studio/studioConstants'
import { deleteCharacter, fetchCharacters, updateCharacterStatus } from '@/services/characterApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'
import { formatCompactNumber, formatRelativeTime } from '@/utils/sanitize'

export interface MyCharactersDrawerProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  activeCharacterId?: string
  onEditCharacter: (characterId: string) => void
  onCharacterDeleted?: (characterId: string) => void
}

type StatusFilter = 'all' | 'published' | 'draft' | 'private' | 'banned'

const STATUS_FILTER_OPTIONS: ReadonlyArray<{ readonly value: StatusFilter; readonly label: string }> = [
  { value: 'all', label: '全部' },
  { value: 'published', label: '已发布' },
  { value: 'draft', label: '草稿' },
  { value: 'private', label: '私密' },
  { value: 'banned', label: '已封禁' },
]

/**
 * 创作者「我的作品」自适应管理抽屉。
 * 统一展示草稿、已发布、私密与被封禁作品，支持状态切换、编辑跳转与经二次确认的软删除。
 */
export function MyCharactersDrawer({
  open,
  onOpenChange,
  activeCharacterId,
  onEditCharacter,
  onCharacterDeleted,
}: MyCharactersDrawerProps) {
  const queryClient = useQueryClient()
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all')
  const [pendingDelete, setPendingDelete] = useState<ApiSchema<'CharacterListItem'> | null>(null)
  const [updatingId, setUpdatingId] = useState<string | null>(null)

  const listQuery = useQuery({
    queryKey: queryKeys.myCharacters({ page_size: 50 }),
    queryFn: ({ signal }) => fetchCharacters({ mine: true, page_size: 50 }, signal),
    enabled: open,
  })

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: CreatorEditableStatus }) =>
      updateCharacterStatus(id, { status }),
    onMutate: ({ id }) => {
      setUpdatingId(id)
    },
    onSuccess: (updated) => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.myCharacters() })
      void queryClient.invalidateQueries({ queryKey: queryKeys.characters() })
      void queryClient.invalidateQueries({ queryKey: queryKeys.character(updated.id) })
      toast.success(`「${updated.name}」已切换为${CHARACTER_STATUS_META[updated.status].label}`)
    },
    onError: (err) => {
      toast.error(extractErrorMessage(err, '切换作品状态失败'))
    },
    onSettled: () => {
      setUpdatingId(null)
    },
  })

  const deleteMutation = useMutation({
    mutationFn: (characterId: string) => deleteCharacter(characterId),
    onSuccess: (res) => {
      const deletedName = pendingDelete?.name ?? '角色卡'
      setPendingDelete(null)
      void queryClient.invalidateQueries({ queryKey: queryKeys.myCharacters() })
      void queryClient.invalidateQueries({ queryKey: queryKeys.characters() })
      void queryClient.removeQueries({ queryKey: queryKeys.character(res.character_id) })
      toast.success(`已删除「${deletedName}」`)
      onCharacterDeleted?.(res.character_id)
    },
    onError: (err) => {
      toast.error(extractErrorMessage(err, '删除角色卡失败'))
    },
  })

  const allItems = listQuery.data?.items ?? []
  const filteredItems =
    statusFilter === 'all' ? allItems : allItems.filter((item) => item.status === (statusFilter as CharacterStatus))

  return (
    <>
      <AdaptiveSheet
        open={open}
        onOpenChange={onOpenChange}
        title="我的作品工坊"
        description="管理你创作与导入的全部角色卡，切换公开状态或快速回到编辑态。"
        desktopVariant="drawer"
        className="max-w-lg"
      >
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              {STATUS_FILTER_OPTIONS.map((option) => (
                <Button
                  key={option.value}
                  variant="subtle"
                  size="sm"
                  aria-pressed={statusFilter === option.value}
                  onClick={() => setStatusFilter(option.value)}
                  className={cn(
                    'h-7 px-2.5 text-xs',
                    statusFilter === option.value && 'bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
                  )}
                >
                  {option.label}
                </Button>
              ))}
            </div>
            <Button
              variant="ghost"
              size="sm"
              loading={listQuery.isFetching}
              aria-label="刷新我的作品列表"
              onClick={() => {
                void listQuery.refetch()
              }}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              刷新
            </Button>
          </div>

          {listQuery.isPending ? (
            <div className="flex flex-col gap-3">
              <Skeleton className="h-28 w-full" />
              <Skeleton className="h-28 w-full" />
              <Skeleton className="h-28 w-full" />
            </div>
          ) : listQuery.isError ? (
            <EmptyState
              icon={<AlertTriangle className="h-5 w-5" aria-hidden="true" />}
              title="作品列表加载失败"
              description={extractErrorMessage(listQuery.error, '暂时无法拉取你的角色列表，请稍后重试')}
              action={
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    void listQuery.refetch()
                  }}
                >
                  重新加载
                </Button>
              }
            />
          ) : filteredItems.length === 0 ? (
            <EmptyState
              icon={<Layers className="h-5 w-5" aria-hidden="true" />}
              title={statusFilter === 'all' ? '还没有创作中的角色卡' : '当前筛选下暂无作品'}
              description={
                statusFilter === 'all'
                  ? '在左侧填写人设或导入 SillyTavern 角色卡后，作品将集中归档在这里。'
                  : '切换状态筛选可查看其他作品。'
              }
            />
          ) : (
            <div className="flex flex-col gap-3">
              {filteredItems.map((item) => {
                const statusMeta = CHARACTER_STATUS_META[item.status]
                const isBanned = item.status === 'banned'
                const isBusy = updatingId === item.id
                const isEditingCurrent = activeCharacterId === item.id

                return (
                  <article
                    key={item.id}
                    className={cn(
                      'flex flex-col gap-3 rounded-2xl border p-3.5 transition-colors',
                      isEditingCurrent
                        ? 'border-amber-400/40 bg-[var(--naro-amber-soft)]/40'
                        : 'border-white/[0.08] bg-white/[0.02] hover:border-white/[0.14]',
                    )}
                  >
                    <div className="flex items-start gap-3">
                      <div className="aspect-[3/4] w-14 shrink-0 overflow-hidden rounded-xl border border-white/[0.1] bg-[#14141a]">
                        {item.avatar_url ? (
                          <img src={item.avatar_url} alt={item.name} className="h-full w-full object-cover" />
                        ) : (
                          <div className="flex h-full w-full items-center justify-center text-sm font-semibold text-[var(--naro-amber-bright)]">
                            {item.name.slice(0, 1)}
                          </div>
                        )}
                      </div>

                      <div className="flex min-w-0 flex-1 flex-col gap-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <h3 className="m-0 truncate text-sm font-semibold text-[var(--naro-text)]">{item.name}</h3>
                          <Badge tone={statusMeta.tone}>{statusMeta.label}</Badge>
                          {isEditingCurrent ? <Badge tone="amber">编辑中</Badge> : null}
                        </div>

                        <p className="m-0 line-clamp-1 text-xs text-[var(--naro-text-secondary)]">
                          {item.tagline || '暂无一句话简介'}
                        </p>

                        <div className="flex flex-wrap items-center gap-2 text-[11px] text-[var(--naro-text-muted)] tabular-nums">
                          <span>{getCategoryLabel(item.category)}</span>
                          <span>·</span>
                          <span>{item.spec_version.toUpperCase()}</span>
                          <span>·</span>
                          <span>对话 {formatCompactNumber(item.metrics.chat_count)}</span>
                          <span>·</span>
                          <span>更新于 {formatRelativeTime(item.updated_at)}</span>
                        </div>
                      </div>
                    </div>

                    {isBanned ? (
                      <p className="m-0 rounded-xl border border-red-400/25 bg-[var(--naro-danger-soft)] px-3 py-2 text-[11px] leading-relaxed text-red-200">
                        该角色已被封禁，无法自助公开发布；请点击「编辑」查阅运营审核说明并修订设定。
                      </p>
                    ) : null}

                    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-2.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => {
                            onEditCharacter(item.id)
                            onOpenChange(false)
                          }}
                        >
                          <PencilLine className="h-3.5 w-3.5" aria-hidden="true" />
                          编辑
                        </Button>

                        {item.status !== 'published' ? (
                          <Button
                            variant="amber"
                            size="sm"
                            disabled={isBanned || isBusy}
                            loading={isBusy}
                            title={isBanned ? '封禁作品禁止自助发布' : '公开发布至角色广场'}
                            onClick={() => statusMutation.mutate({ id: item.id, status: 'published' })}
                          >
                            <Globe className="h-3.5 w-3.5" aria-hidden="true" />
                            发布
                          </Button>
                        ) : null}

                        {item.status !== 'private' && !isBanned ? (
                          <Button
                            variant="subtle"
                            size="sm"
                            disabled={isBusy}
                            onClick={() => statusMutation.mutate({ id: item.id, status: 'private' })}
                          >
                            <EyeOff className="h-3.5 w-3.5" aria-hidden="true" />
                            私密
                          </Button>
                        ) : null}

                        {item.status !== 'draft' && !isBanned ? (
                          <Button
                            variant="subtle"
                            size="sm"
                            disabled={isBusy}
                            onClick={() => statusMutation.mutate({ id: item.id, status: 'draft' })}
                          >
                            <FileEdit className="h-3.5 w-3.5" aria-hidden="true" />
                            草稿
                          </Button>
                        ) : null}
                      </div>

                      <Button
                        variant="danger"
                        size="sm"
                        aria-label={`删除角色 ${item.name}`}
                        disabled={deleteMutation.isPending}
                        onClick={() => setPendingDelete(item)}
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        删除
                      </Button>
                    </div>
                  </article>
                )
              })}
            </div>
          )}
        </div>
      </AdaptiveSheet>

      <ConfirmDialog
        open={Boolean(pendingDelete)}
        onOpenChange={(nextOpen) => {
          if (!nextOpen) setPendingDelete(null)
        }}
        title="确认删除该角色卡？"
        description={`删除后「${pendingDelete?.name ?? ''}」将从角色市场与个人工坊列表中移除，无法继续用于新开对话。`}
        confirmLabel="确认删除"
        destructive
        loading={deleteMutation.isPending}
        onConfirm={() => {
          if (pendingDelete) {
            deleteMutation.mutate(pendingDelete.id)
          }
        }}
      />
    </>
  )
}
