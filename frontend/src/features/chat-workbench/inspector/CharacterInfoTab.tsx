import { useQuery } from '@tanstack/react-query'
import { BookOpen, ExternalLink, RefreshCw, ShieldAlert, Sparkles, Tag, User } from 'lucide-react'
import { useNavigate } from 'react-router'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton } from '@/components/primitives/Card'
import { SafeHtml } from '@/components/primitives/SafeHtml'
import { fetchCharacterDetail } from '@/services/characterApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'

export interface CharacterInfoTabProps {
  characterId: string
  characterBrief?: ApiSchema<'CharacterBriefData'> | null
}

interface ArchiveBlockProps {
  title: string
  content: string
}

function ArchiveBlock({ title, content }: ArchiveBlockProps) {
  return (
    <section className="flex flex-col gap-1.5 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3">
      <h3 className="m-0 text-xs font-semibold tracking-wide text-[var(--naro-amber-bright)]">{title}</h3>
      <p className="m-0 whitespace-pre-wrap break-words text-xs leading-relaxed text-[var(--naro-text-secondary)]">
        {content}
      </p>
    </section>
  )
}

/**
 * Inspector 角色档案快捷检视面板。
 * 展示 3:4 紧凑海报封面、标签、人设描述、场景设定、创作者说明与经 `SafeHtml` 净化的角色序言。
 */
export function CharacterInfoTab({ characterId, characterBrief }: CharacterInfoTabProps) {
  const navigate = useNavigate()

  const detailQuery = useQuery({
    queryKey: queryKeys.character(characterId),
    queryFn: ({ signal }) => fetchCharacterDetail(characterId, signal),
    enabled: Boolean(characterId),
  })

  if (!characterId) {
    return (
      <EmptyState
        icon={<User className="h-5 w-5" aria-hidden="true" />}
        title="未绑定角色档案"
        description="当前会话未关联有效角色卡标识。"
        className="py-8"
      />
    )
  }

  const detail = detailQuery.data
  const displayName = detail?.name ?? characterBrief?.name ?? '角色档案'
  const displayCategory = detail?.category ?? characterBrief?.category ?? ''
  const displayTagline = detail?.tagline ?? characterBrief?.tagline ?? ''
  const displayAvatar = detail?.avatar_url ?? characterBrief?.avatar_url ?? ''

  return (
    <div className="flex flex-col gap-3.5">
      <div className="flex gap-3 rounded-2xl border border-white/[0.08] bg-white/[0.02] p-3">
        <div className="relative w-24 shrink-0 overflow-hidden rounded-xl border border-white/[0.1] bg-[#15151c] aspect-[3/4]">
          {displayAvatar ? (
            <img src={displayAvatar} alt={`${displayName}封面`} className="h-full w-full object-cover" loading="lazy" />
          ) : (
            <div className="flex h-full w-full items-center justify-center bg-gradient-to-b from-amber-500/15 to-transparent text-xl font-semibold text-[var(--naro-amber-bright)]">
              {displayName.slice(0, 1)}
            </div>
          )}
        </div>

        <div className="flex min-w-0 flex-1 flex-col justify-between gap-2">
          <div className="flex flex-col gap-1">
            <div className="flex flex-wrap items-center gap-1.5">
              <h2 className="m-0 truncate text-sm font-semibold text-[var(--naro-text)]">{displayName}</h2>
              {displayCategory ? <Badge tone="neutral">{displayCategory}</Badge> : null}
            </div>
            {displayTagline ? (
              <p className="m-0 line-clamp-3 text-xs leading-relaxed text-[var(--naro-text-secondary)]">
                {displayTagline}
              </p>
            ) : null}
          </div>

          <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-[var(--naro-text-muted)]">
            {detail?.creator?.username ? <span>创作者：{detail.creator.username}</span> : null}
            {detail?.character_version ? <Badge tone="outline">v{detail.character_version}</Badge> : null}
            {(detail?.world_book_entry_count ?? 0) > 0 ? (
              <Badge tone="amber" className="tabular-nums">
                <BookOpen className="h-3 w-3" aria-hidden="true" />
                {detail?.world_book_entry_count} 词条
              </Badge>
            ) : null}
          </div>
        </div>
      </div>

      <Button
        variant="primary"
        size="sm"
        className="w-full"
        onClick={() => void navigate(`/characters/${characterId}`)}
      >
        <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
        查看完整角色页
      </Button>

      {detailQuery.isPending ? (
        <div className="flex flex-col gap-2.5">
          <Skeleton className="h-7 w-2/3" />
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-20 w-full" />
        </div>
      ) : detailQuery.isError || !detail ? (
        <EmptyState
          icon={<ShieldAlert className="h-5 w-5" aria-hidden="true" />}
          title="完整档案加载失败"
          description={extractErrorMessage(detailQuery.error, '暂时无法获取角色完整设定，请重试。')}
          action={
            <Button variant="ghost" size="sm" onClick={() => void detailQuery.refetch()}>
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              重新加载
            </Button>
          }
          className="py-8"
        />
      ) : (
        <div className="flex flex-col gap-3">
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

          {detail.prologue_html?.trim() ? (
            <section className="flex flex-col gap-2 rounded-xl border border-amber-400/20 bg-white/[0.02] p-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <Sparkles className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                  <h3 className="m-0 text-xs font-semibold text-[var(--naro-text)]">角色序言</h3>
                </div>
                <Badge tone="outline">安全净化</Badge>
              </div>
              <SafeHtml html={detail.prologue_html} className="text-xs" />
            </section>
          ) : null}

          {detail.description?.trim() ? <ArchiveBlock title="人设描述" content={detail.description} /> : null}
          {detail.personality?.trim() ? <ArchiveBlock title="性格特质" content={detail.personality} /> : null}
          {detail.scenario?.trim() ? <ArchiveBlock title="场景设定" content={detail.scenario} /> : null}
          {detail.creator_notes?.trim() ? <ArchiveBlock title="创作者说明" content={detail.creator_notes} /> : null}

          {!detail.prologue_html?.trim() &&
          !detail.description?.trim() &&
          !detail.personality?.trim() &&
          !detail.scenario?.trim() &&
          !detail.creator_notes?.trim() ? (
            <p className="m-0 rounded-xl border border-dashed border-white/[0.08] bg-white/[0.02] px-3 py-4 text-center text-xs text-[var(--naro-text-muted)]">
              创作者暂未补充更多公开文字档案。
            </p>
          ) : null}
        </div>
      )}
    </div>
  )
}
