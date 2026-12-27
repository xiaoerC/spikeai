import { useMutation, useQuery } from '@tanstack/react-query'
import axios from 'axios'
import {
  ArrowLeft,
  BookOpen,
  ChevronDown,
  ChevronUp,
  MessageSquare,
  PencilLine,
  RefreshCw,
  ScrollText,
  ShieldAlert,
  Sparkles,
  Tag,
} from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton, SurfaceCard } from '@/components/primitives/Card'
import { SafeHtml } from '@/components/primitives/SafeHtml'
import { CharacterCommentSection } from '@/features/character-detail/CharacterCommentSection'
import { CharacterHeroCard } from '@/features/character-detail/CharacterHeroCard'
import { fetchCharacterDetail } from '@/services/characterApi'
import { createChatSession } from '@/services/chatSessionApi'
import { ApiBusinessError, extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { useAuthStore } from '@/stores/authStore'
import { cn } from '@/utils/cn'

const COLLAPSE_CHAR_THRESHOLD = 260
const COLLAPSE_LINE_THRESHOLD = 5

interface GreetingOption {
  index: number
  label: string
  content: string
}

interface CollapsibleDossierFieldProps {
  title: string
  content: string
}

function CollapsibleDossierField({ title, content }: CollapsibleDossierFieldProps) {
  const [expanded, setExpanded] = useState(false)
  const isLong = content.length > COLLAPSE_CHAR_THRESHOLD || content.split('\n').length > COLLAPSE_LINE_THRESHOLD

  return (
    <div className="flex flex-col gap-2 rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="m-0 text-xs font-semibold tracking-wide text-[var(--naro-amber-bright)]">{title}</h3>
        {isLong ? (
          <Button variant="subtle" size="sm" onClick={() => setExpanded((prev) => !prev)} className="h-7 px-2 text-xs">
            {expanded ? (
              <>
                收起
                <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
              </>
            ) : (
              <>
                展开全文
                <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
              </>
            )}
          </Button>
        ) : null}
      </div>
      <p
        className={cn(
          'm-0 whitespace-pre-wrap break-words text-sm leading-relaxed text-[var(--naro-text-secondary)]',
          isLong && !expanded && 'line-clamp-5',
        )}
      >
        {content}
      </p>
    </div>
  )
}

function CharacterDetailSkeleton() {
  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      <div className="flex flex-col gap-4 lg:col-span-4">
        <SurfaceCard padded={false} className="overflow-hidden">
          <Skeleton className="aspect-[3/4] w-full rounded-none" />
          <div className="flex flex-col gap-3 p-4">
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-11 w-full" />
            <div className="grid grid-cols-2 gap-2">
              <Skeleton className="h-9 w-full" />
              <Skeleton className="h-9 w-full" />
            </div>
            <Skeleton className="h-16 w-full" />
          </div>
        </SurfaceCard>
      </div>

      <div className="flex flex-col gap-5 lg:col-span-8">
        <SurfaceCard className="flex flex-col gap-3">
          <Skeleton className="h-5 w-32" />
          <Skeleton className="h-24 w-full" />
        </SurfaceCard>
        <SurfaceCard className="flex flex-col gap-3">
          <Skeleton className="h-5 w-44" />
          <Skeleton className="h-32 w-full" />
          <Skeleton className="h-10 w-44" />
        </SurfaceCard>
        <SurfaceCard className="flex flex-col gap-3">
          <Skeleton className="h-5 w-40" />
          <Skeleton className="h-28 w-full" />
          <Skeleton className="h-28 w-full" />
        </SurfaceCard>
      </div>
    </div>
  )
}

function isNotFoundError(error: unknown): boolean {
  if (error instanceof ApiBusinessError) {
    return error.status === 404 || error.code === 404
  }
  if (axios.isAxiosError(error)) {
    return error.response?.status === 404
  }
  return false
}

/**
 * 角色详情与社区互动页面（`/characters/:characterId`）。
 * 桌面端采用 12-col 双栏布局（左侧粘性英雄海报卡 + 右侧安全序言、开场白切换、档案与评论区），移动端自适应单栏。
 */
export function CharacterDetailPage() {
  const { characterId = '' } = useParams<{ characterId: string }>()
  const navigate = useNavigate()
  const user = useAuthStore((s) => s.user)
  const openAuthModal = useAuthStore((s) => s.openAuthModal)

  const [selectedGreetingIndex, setSelectedGreetingIndex] = useState(0)

  useEffect(() => {
    if (!characterId) return
    setSelectedGreetingIndex(0)
  }, [characterId])

  const detailQuery = useQuery({
    queryKey: queryKeys.character(characterId),
    queryFn: ({ signal }) => fetchCharacterDetail(characterId, signal),
    enabled: Boolean(characterId),
  })

  const detail = detailQuery.data

  const greetings = useMemo<GreetingOption[]>(() => {
    if (!detail) return []
    const options: GreetingOption[] = []
    if (detail.first_message?.trim()) {
      options.push({
        index: 0,
        label: '主开场白',
        content: detail.first_message,
      })
    }
    const alternates = detail.alternate_greetings ?? []
    alternates.forEach((text, idx) => {
      if (text.trim()) {
        options.push({
          index: idx + 1,
          label: `备用开场白 #${idx + 1}`,
          content: text,
        })
      }
    })
    return options
  }, [detail])

  useEffect(() => {
    if (greetings.length > 0 && !greetings.some((item) => item.index === selectedGreetingIndex)) {
      setSelectedGreetingIndex(greetings[0].index)
    }
  }, [greetings, selectedGreetingIndex])

  const activeGreeting = greetings.find((item) => item.index === selectedGreetingIndex) ?? greetings[0] ?? null

  const startChatMutation = useMutation({
    mutationFn: (greetingIndex: number) =>
      createChatSession({
        character_id: characterId,
        greeting_index: greetingIndex,
      }),
    onSuccess: (session) => {
      toast.success('已开启新的叙事会话')
      void navigate(`/chat/${session.id}`)
    },
    onError: (err) => {
      toast.error(extractErrorMessage(err, '创建对话会话失败，请稍后重试'))
    },
  })

  const handleStartChat = (greetingIndex: number = selectedGreetingIndex) => {
    if (!detail) return
    if (!user) {
      openAuthModal('login')
      return
    }
    startChatMutation.mutate(greetingIndex)
  }

  const isCreator = Boolean(user && detail && user.user_id === detail.creator_id)
  const dossierFields = useMemo(() => {
    if (!detail) return []
    const fields: Array<{ id: string; title: string; content: string }> = []
    if (detail.description?.trim()) {
      fields.push({ id: 'description', title: '角色人设', content: detail.description })
    }
    if (detail.personality?.trim()) {
      fields.push({ id: 'personality', title: '性格特质', content: detail.personality })
    }
    if (detail.scenario?.trim()) {
      fields.push({ id: 'scenario', title: '世界观与场景', content: detail.scenario })
    }
    if (detail.creator_notes?.trim()) {
      fields.push({ id: 'creator_notes', title: '创作者说明', content: detail.creator_notes })
    }
    return fields
  }, [detail])

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Button variant="ghost" size="sm" onClick={() => void navigate('/')}>
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          返回广场
        </Button>

        {isCreator && detail ? (
          <Button variant="amber" size="sm" onClick={() => void navigate(`/studio/${detail.id}`)}>
            <PencilLine className="h-4 w-4" aria-hidden="true" />
            编辑作品
          </Button>
        ) : null}
      </div>

      {!characterId ? (
        <SurfaceCard>
          <EmptyState
            icon={<ShieldAlert className="h-5 w-5" aria-hidden="true" />}
            title="未指定角色标识"
            description="请从角色广场选择一位角色后查看完整档案。"
            action={
              <Button variant="primary" size="md" onClick={() => void navigate('/')}>
                返回广场
              </Button>
            }
          />
        </SurfaceCard>
      ) : detailQuery.isPending ? (
        <CharacterDetailSkeleton />
      ) : detailQuery.isError || !detail ? (
        <SurfaceCard>
          <EmptyState
            icon={<ShieldAlert className="h-5 w-5" aria-hidden="true" />}
            title={isNotFoundError(detailQuery.error) ? '角色不存在或已下架' : '角色详情加载失败'}
            description={extractErrorMessage(detailQuery.error, '暂时无法读取该角色档案，请稍后重试。')}
            action={
              <>
                <Button variant="primary" size="md" onClick={() => void navigate('/')}>
                  返回广场
                </Button>
                {!isNotFoundError(detailQuery.error) ? (
                  <Button variant="ghost" size="md" onClick={() => void detailQuery.refetch()}>
                    <RefreshCw className="h-4 w-4" aria-hidden="true" />
                    重新加载
                  </Button>
                ) : null}
              </>
            }
          />
        </SurfaceCard>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <aside className="min-w-0 lg:sticky lg:top-6 lg:col-span-4 lg:self-start">
            <CharacterHeroCard
              character={detail}
              startingChat={startChatMutation.isPending}
              onStartChat={() => handleStartChat(selectedGreetingIndex)}
            />
          </aside>

          <div className="flex min-w-0 flex-col gap-5 lg:col-span-8">
            {detail.prologue_html?.trim() ? (
              <SurfaceCard className="flex flex-col gap-3">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Sparkles className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                    <h2 className="m-0 text-base font-semibold text-[var(--naro-text)]">角色序言</h2>
                  </div>
                  <Badge tone="outline">安全净化渲染</Badge>
                </div>
                <SafeHtml html={detail.prologue_html} />
              </SurfaceCard>
            ) : null}

            <SurfaceCard className="flex flex-col gap-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <MessageSquare className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                  <h2 className="m-0 text-base font-semibold text-[var(--naro-text)]">开场白预览</h2>
                </div>
                {greetings.length > 0 ? (
                  <span className="text-xs tabular-nums text-[var(--naro-text-muted)]">
                    共 {greetings.length} 条可选开场白
                  </span>
                ) : null}
              </div>

              {greetings.length > 1 ? (
                <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="选择开场白">
                  {greetings.map((item) => {
                    const active = item.index === selectedGreetingIndex
                    return (
                      <Button
                        key={item.index}
                        variant="ghost"
                        size="sm"
                        aria-pressed={active}
                        onClick={() => setSelectedGreetingIndex(item.index)}
                        className={cn(
                          active && 'border-amber-400/45 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
                        )}
                      >
                        {item.label}
                      </Button>
                    )
                  })}
                </div>
              ) : null}

              {activeGreeting ? (
                <div className="rounded-xl border border-white/[0.08] bg-[#0e0e13] p-4">
                  <p className="m-0 whitespace-pre-wrap break-words text-sm leading-relaxed text-[var(--naro-text)]">
                    {activeGreeting.content}
                  </p>
                </div>
              ) : (
                <p className="m-0 rounded-xl border border-dashed border-white/[0.08] bg-white/[0.02] px-4 py-3 text-xs text-[var(--naro-text-muted)]">
                  该角色暂未预设开场白，点击下方按钮即可直接开启自由对话。
                </p>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3">
                <span className="text-xs text-[var(--naro-text-muted)]">
                  {activeGreeting ? `当前选用：${activeGreeting.label}` : '默认开场模式'}
                </span>
                <Button
                  variant="primary"
                  size="md"
                  loading={startChatMutation.isPending}
                  onClick={() => handleStartChat(activeGreeting ? activeGreeting.index : 0)}
                >
                  <MessageSquare className="h-4 w-4" aria-hidden="true" />
                  从此开场白开始对话
                </Button>
              </div>
            </SurfaceCard>

            <SurfaceCard className="flex flex-col gap-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <ScrollText className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                  <h2 className="m-0 text-base font-semibold text-[var(--naro-text)]">角色人设与世界观档案</h2>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge tone="neutral">{detail.category}</Badge>
                  {detail.character_version ? <Badge tone="outline">v{detail.character_version}</Badge> : null}
                  {(detail.world_book_entry_count ?? 0) > 0 ? (
                    <Badge tone="amber" className="tabular-nums">
                      <BookOpen className="h-3 w-3" aria-hidden="true" />
                      世界书 {detail.world_book_entry_count} 词条
                    </Badge>
                  ) : null}
                </div>
              </div>

              {(detail.tags ?? []).length > 0 ? (
                <div className="flex flex-wrap items-center gap-1.5">
                  <Tag className="h-3.5 w-3.5 text-[var(--naro-text-muted)]" aria-hidden="true" />
                  {(detail.tags ?? []).map((tag) => (
                    <Badge key={tag} tone="neutral">
                      #{tag}
                    </Badge>
                  ))}
                </div>
              ) : null}

              {dossierFields.length > 0 ? (
                <div className="flex flex-col gap-3">
                  {dossierFields.map((field) => (
                    <CollapsibleDossierField key={field.id} title={field.title} content={field.content} />
                  ))}
                </div>
              ) : (
                <p className="m-0 text-xs text-[var(--naro-text-muted)]">创作者暂未公开更多文字档案设定。</p>
              )}
            </SurfaceCard>

            <CharacterCommentSection
              characterId={detail.id}
              characterCreatorId={detail.creator_id}
              initialCommentCount={detail.metrics.comment_count ?? 0}
            />
          </div>
        </div>
      )}
    </div>
  )
}
