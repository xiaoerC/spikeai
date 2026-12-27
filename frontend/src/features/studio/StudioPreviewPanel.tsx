import {
  AlertTriangle,
  BookOpen,
  Download,
  ExternalLink,
  FileCode2,
  Image as ImageIcon,
  MessageSquareQuote,
  Sparkles,
} from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { Badge, SurfaceCard } from '@/components/primitives/Card'
import { SafeHtml } from '@/components/primitives/SafeHtml'
import {
  CHARACTER_STATUS_META,
  type CharacterStatus,
  getCategoryLabel,
  type StudioFormState,
} from '@/features/studio/studioConstants'
import { exportCharacterCardFile } from '@/services/characterApi'
import { extractErrorMessage } from '@/services/http'
import { cn } from '@/utils/cn'

export interface StudioPreviewPanelProps {
  form: StudioFormState
  characterId?: string
  characterStatus?: CharacterStatus
  reviewNote?: string
  worldBookEntryCount?: number
}

type PreviewTab = 'greeting' | 'prologue'

/**
 * 创作工坊右侧实时预览工作台。
 * 同步渲染 3:4 电影感角色海报卡、开场白与 SafeHtml 安全序言预览，并在编辑态提供快捷导出与详情跳转。
 */
export function StudioPreviewPanel({
  form,
  characterId,
  characterStatus,
  reviewNote,
  worldBookEntryCount = 0,
}: StudioPreviewPanelProps) {
  const navigate = useNavigate()
  const [previewTab, setPreviewTab] = useState<PreviewTab>('greeting')
  const [activeGreetingIndex, setActiveGreetingIndex] = useState(0)
  const [exportingFormat, setExportingFormat] = useState<'png' | 'json' | null>(null)

  const displayName = form.name.trim() || '未命名角色'
  const displayTagline = form.tagline.trim() || '写一句令人驻足的命运钩子，将在角色广场海报底部呈现…'
  const categoryLabel = getCategoryLabel(form.category)
  const statusMeta = characterStatus ? CHARACTER_STATUS_META[characterStatus] : null

  const greetingCandidates = [
    { id: 'primary', label: '主开场白', text: form.first_message.trim() },
    ...form.alternate_greetings
      .map((item, idx) => ({
        id: item.id,
        label: `备用 ${idx + 1}`,
        text: item.text.trim(),
      }))
      .filter((item) => item.text.length > 0),
  ]

  const safeGreetingIndex = activeGreetingIndex < greetingCandidates.length ? activeGreetingIndex : 0
  const currentGreeting = greetingCandidates[safeGreetingIndex]

  const handleExport = async (format: 'png' | 'json') => {
    if (!characterId) return
    setExportingFormat(format)
    try {
      await exportCharacterCardFile(characterId, displayName, {
        format,
        spec: form.spec_version,
      })
      toast.success(`已导出 ${form.spec_version.toUpperCase()} ${format.toUpperCase()} 角色卡`)
    } catch (err) {
      toast.error(extractErrorMessage(err, '导出角色卡失败，请稍后重试'))
    } finally {
      setExportingFormat(null)
    }
  }

  return (
    <SurfaceCard className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
          <h2 className="m-0 text-sm font-semibold text-[var(--naro-text)]">实时海报与叙事预览</h2>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {statusMeta ? <Badge tone={statusMeta.tone}>{statusMeta.label}</Badge> : null}
          <Badge tone="amber">{form.spec_version.toUpperCase()}</Badge>
        </div>
      </div>

      {characterStatus === 'banned' ? (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-red-400/30 bg-[var(--naro-danger-soft)] p-3 text-xs text-red-200"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--naro-danger)]" aria-hidden="true" />
          <div className="flex flex-col gap-1">
            <span className="font-semibold text-red-100">当前作品处于运营封禁状态</span>
            <p className="m-0 leading-relaxed text-red-200/90">
              {reviewNote?.trim() || '该角色卡暂不可自助公开发布，你可继续修订设定后联系审核复核。'}
            </p>
          </div>
        </div>
      ) : null}

      <div className="@container mx-auto w-full max-w-sm">
        <article
          aria-label="角色海报实时预览"
          className="relative aspect-[3/4] w-full overflow-hidden rounded-2xl border border-white/[0.1] bg-[#0e0e12] shadow-2xl"
        >
          {form.avatar_url.trim() ? (
            <img src={form.avatar_url.trim()} alt={`${displayName} 封面预览`} className="h-full w-full object-cover" />
          ) : (
            <div className="flex h-full w-full flex-col items-center justify-center gap-3 bg-[radial-gradient(circle_at_50%_24%,rgba(245,158,11,0.16),transparent_60%),linear-gradient(180deg,#16161d_0%,#0b0b0f_100%)] p-6 text-center">
              <div className="flex h-16 w-16 items-center justify-center rounded-2xl border border-amber-400/30 bg-[var(--naro-amber-soft)] text-2xl font-semibold text-[var(--naro-amber-bright)]">
                {displayName.slice(0, 1)}
              </div>
              <span className="text-xs text-[var(--naro-text-muted)]">上传 3:4 电影感海报封面</span>
            </div>
          )}

          <div className="pointer-events-none absolute inset-x-0 top-0 flex items-center justify-between gap-2 bg-gradient-to-b from-black/75 via-black/30 to-transparent p-3.5">
            <Badge tone="neutral" className="border-white/15 bg-black/55 backdrop-blur-sm">
              {categoryLabel}
            </Badge>
            {form.is_nsfw ? (
              <Badge tone="danger" className="bg-red-950/75 backdrop-blur-sm">
                18+
              </Badge>
            ) : null}
          </div>

          <div className="pointer-events-none absolute inset-x-0 bottom-0 flex flex-col gap-2 bg-gradient-to-t from-[#09090b] via-[#09090b]/85 to-transparent px-4 pt-16 pb-4">
            <h3 className="m-0 truncate text-lg font-semibold tracking-tight text-[var(--naro-text)]">{displayName}</h3>
            <p className="m-0 line-clamp-2 text-xs leading-relaxed text-[var(--naro-text-secondary)]">
              {displayTagline}
            </p>
            {form.tags.length > 0 ? (
              <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                {form.tags.slice(0, 3).map((tag) => (
                  <span
                    key={tag}
                    className="rounded-md border border-white/[0.1] bg-white/[0.06] px-2 py-0.5 text-[11px] text-[var(--naro-text-secondary)]"
                  >
                    #{tag}
                  </span>
                ))}
                {form.tags.length > 3 ? (
                  <span className="text-[11px] text-[var(--naro-text-muted)] tabular-nums">
                    +{form.tags.length - 3}
                  </span>
                ) : null}
              </div>
            ) : null}
          </div>
        </article>
      </div>

      {form.banner_url.trim() ? (
        <div className="flex flex-col gap-1.5">
          <div className="flex items-center gap-1.5 text-xs text-[var(--naro-text-muted)]">
            <ImageIcon className="h-3.5 w-3.5" aria-hidden="true" />
            <span>详情页横幅预览</span>
          </div>
          <div className="aspect-[16/6] w-full overflow-hidden rounded-xl border border-white/[0.08] bg-[#121216]">
            <img src={form.banner_url.trim()} alt={`${displayName} 横幅预览`} className="h-full w-full object-cover" />
          </div>
        </div>
      ) : null}

      <div className="flex flex-col gap-3">
        <div className="grid grid-cols-2 gap-1.5 rounded-xl border border-white/[0.08] bg-white/[0.03] p-1">
          <Button
            variant="subtle"
            size="sm"
            aria-pressed={previewTab === 'greeting'}
            onClick={() => setPreviewTab('greeting')}
            className={cn(
              'h-8 text-xs',
              previewTab === 'greeting' && 'bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
            )}
          >
            <MessageSquareQuote className="h-3.5 w-3.5" aria-hidden="true" />
            开场白预览
          </Button>
          <Button
            variant="subtle"
            size="sm"
            aria-pressed={previewTab === 'prologue'}
            onClick={() => setPreviewTab('prologue')}
            className={cn(
              'h-8 text-xs',
              previewTab === 'prologue' && 'bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
            )}
          >
            <FileCode2 className="h-3.5 w-3.5" aria-hidden="true" />
            安全序言预览
          </Button>
        </div>

        {previewTab === 'greeting' ? (
          <div className="flex flex-col gap-2.5 rounded-xl border border-white/[0.08] bg-white/[0.02] p-4">
            {greetingCandidates.length > 1 ? (
              <div className="flex flex-wrap items-center gap-1.5">
                {greetingCandidates.map((item, idx) => (
                  <Button
                    key={item.id}
                    variant={safeGreetingIndex === idx ? 'amber' : 'ghost'}
                    size="sm"
                    className="h-7 px-2.5 text-[11px]"
                    onClick={() => setActiveGreetingIndex(idx)}
                  >
                    {item.label}
                  </Button>
                ))}
              </div>
            ) : null}

            {currentGreeting?.text ? (
              <p className="m-0 max-h-60 overflow-y-auto whitespace-pre-wrap text-sm leading-relaxed text-[var(--naro-text-secondary)]">
                {currentGreeting.text}
              </p>
            ) : (
              <p className="m-0 text-xs leading-relaxed text-[var(--naro-text-muted)]">
                暂未编写开场白。在左侧填写首条开场白后，可在此实时预览角色入场的第一句话。
              </p>
            )}
          </div>
        ) : (
          <div className="max-h-72 overflow-y-auto rounded-xl border border-white/[0.08] bg-white/[0.02] p-4">
            <SafeHtml
              html={form.prologue_html}
              emptyFallback="尚未配置展示序言。点击左侧「生成安全序言」可由后端按人设自动生成经严格转义的序言片段。"
            />
          </div>
        )}
      </div>

      {characterId ? (
        <div className="flex flex-col gap-3 border-t border-white/[0.08] pt-4">
          {worldBookEntryCount > 0 ? (
            <div className="flex items-center gap-2 rounded-xl border border-amber-400/20 bg-[var(--naro-amber-soft)] px-3 py-2 text-xs text-[var(--naro-amber-bright)]">
              <BookOpen className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="tabular-nums">已绑定单轨世界书 · {worldBookEntryCount} 条词条（导出时自动封装）</span>
            </div>
          ) : null}

          <div className="grid grid-cols-2 gap-2">
            <Button
              variant="ghost"
              size="sm"
              loading={exportingFormat === 'png'}
              disabled={exportingFormat !== null && exportingFormat !== 'png'}
              onClick={() => {
                void handleExport('png')
              }}
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              导出 PNG
            </Button>
            <Button
              variant="ghost"
              size="sm"
              loading={exportingFormat === 'json'}
              disabled={exportingFormat !== null && exportingFormat !== 'json'}
              onClick={() => {
                void handleExport('json')
              }}
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              导出 JSON
            </Button>
          </div>

          <Button
            variant="subtle"
            size="sm"
            className="w-full justify-center"
            onClick={() => {
              navigate(`/characters/${characterId}`)
            }}
          >
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            前往角色详情页
          </Button>
        </div>
      ) : null}
    </SurfaceCard>
  )
}
