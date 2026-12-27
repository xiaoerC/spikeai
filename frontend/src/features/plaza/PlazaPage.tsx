import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import { BookOpen, Copy, Eye, Sliders } from 'lucide-react'
import { useEffect, useState } from 'react'
import { toast } from 'sonner'
import { AdaptiveSheet } from '@/components/primitives/AdaptiveSheet'
import { Button } from '@/components/primitives/Button'
import { Badge, type BadgeTone, EmptyState, Skeleton, SurfaceCard } from '@/components/primitives/Card'
import { Input } from '@/components/primitives/Input'
import { fetchPublicSystemPresets } from '@/services/communityApi'
import * as ecoApi from '@/services/ecosystemApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import { useAuthStore } from '@/stores/authStore'
import type { ApiSchema } from '@/types/api'

type PlazaTab = 'worldbooks' | 'presets'
type Preset = ApiSchema<'TavernPresetData'>
type Metric = readonly [string, string | number]
type InspectTarget = { kind: 'book'; id: string } | { kind: 'preset'; preset: Preset } | null
type SheetRow = {
  id: string
  title: string
  badges: Array<[string, BadgeTone]>
  right?: string
  tags?: string[]
  content: string
}

const PAGE_SIZE = 12
const ROLES = { system: '系统', user: '用户', assistant: '助手' } as const
const GRID = 'grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3'
const CARD = '@container naro-surface-card flex flex-col justify-between gap-4 p-5 hover:border-amber-400/30'
const BOX = 'flex flex-col gap-2 rounded-xl border border-white/[0.08] bg-[#121216] p-3'
const MUTED = 'text-xs tabular-nums text-[var(--naro-text-muted)]'
const BODY =
  'm-0 line-clamp-4 whitespace-pre-wrap break-words text-xs leading-relaxed text-[var(--naro-text-secondary)]'

const cloneName = (src: string, suffix: string) =>
  `${(src.trim() || '未命名配置').slice(0, Math.max(1, 118 - suffix.length))}（${suffix}）`

const samplingMetrics = (p?: ApiSchema<'SamplingParamsSchema'>): readonly Metric[] => [
  ['Temperature', p?.temperature ?? 0.85],
  ['Top P', p?.top_p ?? 0.95],
  ['Max Tokens', p?.max_tokens ?? 2048],
]

function buildPresetRows(preset: Preset): SheetRow[] {
  const slots = preset.prompts_json ?? []
  const byId = new Map(slots.map((s) => [s.identifier, s]))
  const ordered = (preset.prompt_order_json ?? []).flatMap((o) => {
    const slot = byId.get(o.identifier)
    return slot ? [{ slot, enabled: o.enabled !== false && slot.enabled !== false }] : []
  })
  const list = ordered.length ? ordered : slots.map((slot) => ({ slot, enabled: slot.enabled !== false }))
  return list.map(({ slot, enabled }) => ({
    id: slot.identifier,
    title: slot.name || slot.identifier,
    badges: [
      [ROLES[slot.role ?? 'system'], 'outline'],
      [enabled ? '启用' : '停用', enabled ? 'success' : 'neutral'],
    ],
    content: slot.content || (slot.marker ? '内置动态上下文占位标记' : '空白槽位'),
  }))
}

async function cloneWorldBookWithEntries(worldbookId: string) {
  const d = await ecoApi.fetchWorldBookDetail(worldbookId)
  const created = await ecoApi.createWorldBook({
    name: cloneName(d.name, '副本'),
    description: d.description ?? '',
    is_public: false,
    scan_depth: d.scan_depth ?? 6,
    token_budget: d.token_budget ?? 2048,
    recursive_scan: d.recursive_scan ?? false,
    max_recursion_depth: d.max_recursion_depth ?? 2,
  })
  const entries = d.entries ?? []
  for (const {
    id: _id,
    world_book_id: _w,
    created_at: _c,
    updated_at: _u,
    token_count: _t,
    has_embedding: _h,
    content_digest: _d,
    ...payload
  } of entries) {
    await ecoApi.createWorldBookEntry(created.id, payload)
  }
  return { name: created.name, count: entries.length }
}

function MetricStrip({ items }: { items: readonly Metric[] }) {
  return (
    <div className="grid grid-cols-3 gap-2 rounded-xl border border-white/[0.08] bg-white/[0.02] p-2.5 text-center tabular-nums">
      {items.map(([k, v]) => (
        <div key={k} className="flex flex-col gap-0.5">
          <span className="text-[11px] text-[var(--naro-text-muted)]">{k}</span>
          <span className="text-xs font-semibold text-[var(--naro-text)]">{v}</span>
        </div>
      ))}
    </div>
  )
}

/**
 * 公开世界书与系统酒馆预设广场主视图（`/plaza`）。
 * 支持公开浏览、实时防抖搜索、抽屉只读检视词条与预设结构，以及登录后一键克隆至个人库。
 */
export function PlazaPage() {
  const queryClient = useQueryClient()
  const isAuth = useAuthStore((s) => Boolean(s.user || s.accessToken))
  const openAuthModal = useAuthStore((s) => s.openAuthModal)
  const [tab, setTab] = useState<PlazaTab>('worldbooks')
  const [searchInput, setSearchInput] = useState('')
  const [keyword, setKeyword] = useState('')
  const [page, setPage] = useState(1)
  const [inspectTarget, setInspectTarget] = useState<InspectTarget>(null)
  const [cloningId, setCloningId] = useState<string | null>(null)

  useEffect(() => {
    const trimmed = searchInput.trim()
    if (trimmed === keyword) return undefined
    const timer = window.setTimeout(() => {
      setKeyword(trimmed)
      setPage(1)
    }, 280)
    return () => window.clearTimeout(timer)
  }, [searchInput, keyword])

  const wbParams = { scope: 'public' as const, keyword: keyword || undefined, page, page_size: PAGE_SIZE }
  const wbQuery = useQuery({
    queryKey: queryKeys.worldbooks(wbParams),
    queryFn: ({ signal }) => ecoApi.fetchWorldBooks(wbParams, signal),
    placeholderData: keepPreviousData,
  })
  const presetQuery = useQuery({
    queryKey: queryKeys.publicSystemPresets(),
    queryFn: ({ signal }) => fetchPublicSystemPresets(signal),
  })
  const inspectBookId = inspectTarget?.kind === 'book' ? inspectTarget.id : ''
  const bookDetailQuery = useQuery({
    queryKey: queryKeys.worldbookDetail(inspectBookId),
    queryFn: ({ signal }) => ecoApi.fetchWorldBookDetail(inspectBookId, signal),
    enabled: Boolean(inspectBookId),
  })

  const wbTotal = wbQuery.data?.total ?? 0
  const totalPages = Math.max(1, Math.ceil(wbTotal / PAGE_SIZE))
  const hasMoreWb = wbQuery.data?.has_more ?? page < totalPages
  const presets = presetQuery.data?.items ?? []
  const isBookTab = tab === 'worldbooks'
  const activeQuery = isBookTab ? wbQuery : presetQuery

  const runClone = async (id: string, fallback: string, task: () => Promise<string>) => {
    if (!isAuth) return openAuthModal('login')
    if (cloningId) return
    setCloningId(id)
    try {
      toast.success(await task())
    } catch (err) {
      toast.error(extractErrorMessage(err, fallback))
    } finally {
      setCloningId(null)
    }
  }

  const handleCloneBook = (bookId: string) =>
    void runClone(bookId, '克隆世界书失败', async () => {
      const { name, count } = await cloneWorldBookWithEntries(bookId)
      await queryClient.invalidateQueries({ queryKey: queryKeys.worldbooks() })
      return `已克隆世界书「${name}」（共复制 ${count} 条词条）`
    })

  const handleClonePreset = (preset: Preset) =>
    void runClone(preset.id, '克隆酒馆预设失败', async () => {
      const created = await ecoApi.createTavernPreset({
        name: cloneName(preset.name, '我的副本'),
        description: preset.description ?? '',
        is_default: false,
        sampling_params_json: preset.sampling_params_json,
        prompts_json: preset.prompts_json,
        prompt_order_json: preset.prompt_order_json,
        regex_scripts_json: preset.regex_scripts_json,
        formatting_json: preset.formatting_json,
      })
      await queryClient.invalidateQueries({ queryKey: queryKeys.presets() })
      return `已克隆为个人预设「${created.name}」`
    })

  const book = bookDetailQuery.data
  const preset = inspectTarget?.kind === 'preset' ? inspectTarget.preset : null
  const sheetRows: SheetRow[] = preset
    ? buildPresetRows(preset)
    : (book?.entries ?? []).map((e) => ({
        id: e.id,
        title: e.title || '未命名词条',
        badges: e.constant ? [['常驻', 'amber']] : [],
        right: `${e.token_count ?? 0} tok`,
        tags: e.keys ?? [],
        content: e.content,
      }))

  const cards = isBookTab
    ? (wbQuery.data?.items ?? []).map((wb) => ({
        id: wb.id,
        title: wb.name,
        badge: wb.recursive_scan ? '递归扫描' : '',
        tag: `v${wb.version ?? 1}`,
        desc: wb.description || '创作者尚未填写世界书设定说明。',
        metrics: [
          ['词条数', `${wb.entry_count ?? 0} 条`],
          ['扫描深度', `${wb.scan_depth ?? 6} 轮`],
          ['Token 预算', wb.token_budget ?? 2048],
        ] as readonly Metric[],
        meta: [] as string[],
        inspect: () => setInspectTarget({ kind: 'book', id: wb.id }),
        clone: () => handleCloneBook(wb.id),
      }))
    : presets.map((p) => ({
        id: p.id,
        title: p.name,
        badge: p.is_default ? '默认推荐' : '',
        tag: '系统内置',
        desc: p.description || '系统内置酒馆采样参数与提示词编排模板。',
        metrics: samplingMetrics(p.sampling_params_json),
        meta: [`提示词槽位 ${p.prompts_json?.length ?? 0} 个`, `正则脚本 ${p.regex_scripts_json?.length ?? 0} 条`],
        inspect: () => setInspectTarget({ kind: 'preset', preset: p }),
        clone: () => handleClonePreset(p),
      }))

  const sheetTitle = preset ? preset.name : (book?.name ?? '世界书词条检视')
  const sheetDesc = preset
    ? preset.description || '只读检视系统酒馆预设采样参数与提示词槽位。'
    : book
      ? `${book.entries?.length ?? 0} 条词条 · 扫描深度 ${book.scan_depth ?? 6} 轮 · 预算 ${book.token_budget ?? 2048} tok · v${book.version ?? 1}`
      : '只读检视公开世界书全部词条与触发关键词。'

  const emptyTitle = isBookTab ? (keyword ? '未找到匹配的公开世界书' : '暂无公开世界书') : '暂无启用态系统酒馆预设'
  const emptyDesc = isBookTab
    ? keyword
      ? `没有与「${keyword}」匹配的世界书。`
      : '公开共享世界书将展示在此处。'
    : '系统启用预设将展示在此处。'

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-5">
      <SurfaceCard className="naro-ambient-aura flex flex-col gap-3">
        <h1 className="m-0 text-xl font-semibold tracking-tight text-[var(--naro-text)] md:text-2xl">
          叙梦 Naro · 设定与预设广场
        </h1>
        <p className="m-0 text-xs text-[var(--naro-text-muted)]">
          公开浏览共享世界书与系统内置酒馆预设，检视结构并一键克隆至个人库。
        </p>
        <div
          role="tablist"
          aria-label="广场资源分类"
          className="inline-flex w-fit flex-wrap gap-1.5 rounded-xl border border-white/[0.1] bg-white/[0.03] p-1"
        >
          <Button
            role="tab"
            aria-selected={isBookTab}
            variant={isBookTab ? 'amber' : 'subtle'}
            onClick={() => setTab('worldbooks')}
          >
            <BookOpen className="h-4 w-4" aria-hidden="true" />
            公开世界书{wbQuery.data ? ` (${wbTotal})` : ''}
          </Button>
          <Button
            role="tab"
            aria-selected={!isBookTab}
            variant={!isBookTab ? 'amber' : 'subtle'}
            onClick={() => setTab('presets')}
          >
            <Sliders className="h-4 w-4" aria-hidden="true" />
            酒馆预设广场{presetQuery.data ? ` (${presets.length})` : ''}
          </Button>
        </div>
      </SurfaceCard>

      <section aria-label={isBookTab ? '公开世界书列表' : '系统酒馆预设广场'} className="flex flex-col gap-4">
        {isBookTab ? (
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <Input
              type="search"
              aria-label="搜索公开世界书"
              value={searchInput}
              placeholder="搜索公开世界书名称或设定简介…"
              onChange={(e) => setSearchInput(e.target.value)}
              className="sm:max-w-md"
            />
            <span className={MUTED}>共 {wbTotal.toLocaleString('zh-CN')} 本公开世界书</span>
          </div>
        ) : null}

        {activeQuery.isPending ? (
          <div className={GRID}>
            {[1, 2, 3, 4, 5, 6].map((k) => (
              <Skeleton key={k} className="h-52 w-full rounded-2xl" />
            ))}
          </div>
        ) : activeQuery.isError ? (
          <SurfaceCard role="alert" className="flex flex-wrap items-center justify-between gap-3">
            <span className="text-sm text-[var(--naro-danger)]">
              {extractErrorMessage(activeQuery.error, isBookTab ? '公开世界书加载失败' : '系统酒馆预设加载失败')}
            </span>
            <Button variant="ghost" size="sm" onClick={() => void activeQuery.refetch()}>
              重试
            </Button>
          </SurfaceCard>
        ) : cards.length === 0 ? (
          <EmptyState title={emptyTitle} description={emptyDesc} />
        ) : (
          <>
            <div className={GRID}>
              {cards.map((c) => (
                <article key={c.id} className={CARD}>
                  <div className="flex flex-col gap-3">
                    <div className="flex items-start justify-between gap-2">
                      <h2 className="m-0 line-clamp-1 text-base font-semibold text-[var(--naro-text)]">{c.title}</h2>
                      <div className="flex shrink-0 items-center gap-1.5">
                        {c.badge ? <Badge tone="amber">{c.badge}</Badge> : null}
                        <Badge tone="outline" className="tabular-nums">
                          {c.tag}
                        </Badge>
                      </div>
                    </div>
                    <p className="m-0 line-clamp-2 min-h-[2.4rem] text-xs leading-relaxed text-[var(--naro-text-secondary)]">
                      {c.desc}
                    </p>
                    <MetricStrip items={c.metrics} />
                    {c.meta.length > 0 ? (
                      <div className={`flex flex-wrap gap-3 ${MUTED}`}>
                        {c.meta.map((t) => (
                          <span key={t}>{t}</span>
                        ))}
                      </div>
                    ) : null}
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-3">
                    <Button variant="ghost" size="sm" onClick={c.inspect}>
                      <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                      {isBookTab ? '检视词条' : '检视结构'}
                    </Button>
                    <Button
                      variant="primary"
                      size="sm"
                      loading={cloningId === c.id}
                      disabled={Boolean(cloningId && cloningId !== c.id)}
                      onClick={c.clone}
                    >
                      <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                      {isBookTab ? '一键克隆到我的世界书' : '克隆为个人预设'}
                    </Button>
                  </div>
                </article>
              ))}
            </div>
            {isBookTab && totalPages > 1 ? (
              <div className="flex items-center justify-center gap-3 pt-1">
                <Button variant="ghost" size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                  上一页
                </Button>
                <span className={MUTED}>
                  第 {page} / {totalPages} 页
                </span>
                <Button variant="ghost" size="sm" disabled={!hasMoreWb} onClick={() => setPage((p) => p + 1)}>
                  下一页
                </Button>
              </div>
            ) : null}
          </>
        )}
      </section>

      <AdaptiveSheet
        open={Boolean(inspectTarget)}
        onOpenChange={(o) => !o && setInspectTarget(null)}
        title={sheetTitle}
        description={sheetDesc}
      >
        {inspectTarget?.kind === 'book' && bookDetailQuery.isPending ? (
          <Skeleton className="h-44 w-full" />
        ) : inspectTarget?.kind === 'book' && (bookDetailQuery.isError || !book) ? (
          <div role="alert" className="flex items-center justify-between gap-2 text-xs text-[var(--naro-danger)]">
            <span>{extractErrorMessage(bookDetailQuery.error, '世界书详情加载失败')}</span>
            <Button variant="ghost" size="sm" onClick={() => void bookDetailQuery.refetch()}>
              重试
            </Button>
          </div>
        ) : inspectTarget ? (
          <div className="flex flex-col gap-3.5">
            {preset ? (
              <>
                <MetricStrip items={samplingMetrics(preset.sampling_params_json)} />
                <div className="flex items-center justify-between gap-2">
                  <h3 className="m-0 text-xs font-semibold text-[var(--naro-text)]">提示词槽位摘要</h3>
                  <span className={MUTED}>
                    {sheetRows.length} 槽位 · {preset.regex_scripts_json?.length ?? 0} 条正则
                  </span>
                </div>
              </>
            ) : null}
            {sheetRows.length === 0 ? (
              <EmptyState title={preset ? '暂无提示词槽位' : '该世界书暂无公开词条'} className="py-8" />
            ) : (
              sheetRows.map((r) => (
                <div key={r.id} className={BOX}>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-xs font-semibold text-[var(--naro-text)]">{r.title}</span>
                      {r.badges.map(([label, tone]) => (
                        <Badge key={label} tone={tone}>
                          {label}
                        </Badge>
                      ))}
                    </div>
                    {r.right ? (
                      <span className="text-[11px] tabular-nums text-[var(--naro-text-muted)]">{r.right}</span>
                    ) : null}
                  </div>
                  {r.tags?.length ? (
                    <div className="flex flex-wrap gap-1.5">
                      {r.tags.map((kw) => (
                        <Badge key={`${r.id}-${kw}`} tone="neutral">
                          {kw}
                        </Badge>
                      ))}
                    </div>
                  ) : null}
                  <p className={BODY}>{r.content}</p>
                </div>
              ))
            )}
          </div>
        ) : null}
      </AdaptiveSheet>
    </div>
  )
}
