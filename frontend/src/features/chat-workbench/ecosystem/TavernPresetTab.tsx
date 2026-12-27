import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Lock, Pencil, Plus, Sliders, Trash2 } from 'lucide-react'
import { type FormEvent, useMemo, useState } from 'react'
import { toast } from 'sonner'
import { AdaptiveSheet } from '@/components/primitives/AdaptiveSheet'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton } from '@/components/primitives/Card'
import { ConfirmDialog } from '@/components/primitives/ConfirmDialog'
import { FieldLabel, Input, Textarea } from '@/components/primitives/Input'
import { TavernRegexSandbox } from '@/features/chat-workbench/ecosystem/TavernRegexSandbox'
import { createTavernPreset, deleteTavernPreset, fetchTavernPresets, updateTavernPreset } from '@/services/ecosystemApi'
import { extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'

export interface TavernPresetTabProps {
  /** 当前对话会话 ID。 */
  sessionId: string
  /** 当前会话绑定的酒馆预设 ID（为空时跟随默认配置）。 */
  activePresetId: string | null
  /** 切换当前会话绑定酒馆预设的回调。 */
  onSelectPreset: (presetId: string | null) => Promise<void>
}

interface PresetEditorDraft {
  name: string
  description: string
  temperature: string
  topP: string
  maxTokens: string
  mainPrompt: string
  isDefault: boolean
}

function createInitialDraft(preset?: ApiSchema<'TavernPresetData'> | null): PresetEditorDraft {
  const sampling = preset?.sampling_params_json
  const mainSlot = (preset?.prompts_json ?? []).find((slot) => slot.identifier === 'main') ?? preset?.prompts_json?.[0]
  return {
    name: preset?.name ?? '',
    description: preset?.description ?? '',
    temperature: String(sampling?.temperature ?? 0.85),
    topP: String(sampling?.top_p ?? 0.95),
    maxTokens: String(sampling?.max_tokens ?? 2048),
    mainPrompt: mainSlot?.content ?? '',
    isDefault: preset?.is_default ?? false,
  }
}

function clampNumber(raw: string, min: number, max: number, fallback: number): number {
  const parsed = Number.parseFloat(raw)
  if (!Number.isFinite(parsed)) return fallback
  return Math.min(max, Math.max(min, parsed))
}

/**
 * 右侧 Inspector「酒馆预设与安全正则沙箱」生态面板。
 * 区分系统只读预设与个人可维护预设，支持会话绑定、采样与槽位编辑及 0.2s 防 ReDoS 正则沙箱调试。
 */
export function TavernPresetTab({ sessionId, activePresetId, onSelectPreset }: TavernPresetTabProps) {
  const queryClient = useQueryClient()
  const [selectingId, setSelectingId] = useState<string | null>(null)
  const [editorOpen, setEditorOpen] = useState(false)
  const [editingPreset, setEditingPreset] = useState<ApiSchema<'TavernPresetData'> | null>(null)
  const [draft, setDraft] = useState<PresetEditorDraft>(() => createInitialDraft(null))
  const [deleteTarget, setDeleteTarget] = useState<ApiSchema<'TavernPresetData'> | null>(null)

  const presetsQuery = useQuery({
    queryKey: queryKeys.presets(),
    queryFn: ({ signal }) => fetchTavernPresets(signal),
  })

  const { systemPresets, userPresets } = useMemo(() => {
    const items = presetsQuery.data?.items ?? []
    return {
      systemPresets: items.filter((item) => item.scope === 'system'),
      userPresets: items.filter((item) => item.scope === 'user'),
    }
  }, [presetsQuery.data])

  const savePresetMutation = useMutation({
    mutationFn: async () => {
      const cleanedName = draft.name.trim()
      if (!cleanedName) {
        throw new Error('请输入预设名称')
      }
      const sampling: ApiSchema<'SamplingParamsSchema'> = {
        ...(editingPreset?.sampling_params_json ?? {}),
        temperature: clampNumber(draft.temperature, 0, 2, 0.85),
        top_p: clampNumber(draft.topP, 0, 1, 0.95),
        max_tokens: Math.round(clampNumber(draft.maxTokens, 16, 32768, 2048)),
      }
      const cleanedPrompt = draft.mainPrompt.trim()
      const existingSlots = editingPreset?.prompts_json ?? []
      const hasMain = existingSlots.some((slot) => slot.identifier === 'main')
      const nextSlots: ApiSchema<'PromptSlotSchema'>[] = cleanedPrompt
        ? hasMain
          ? existingSlots.map((slot) => (slot.identifier === 'main' ? { ...slot, content: cleanedPrompt } : slot))
          : [
              {
                identifier: 'main',
                name: '核心叙事指令',
                role: 'system',
                content: cleanedPrompt,
                marker: false,
                enabled: true,
              },
              ...existingSlots,
            ]
        : existingSlots

      const nextOrder: ApiSchema<'PromptOrderItemSchema'>[] =
        (editingPreset?.prompt_order_json ?? []).length > 0
          ? (editingPreset?.prompt_order_json ?? [])
          : nextSlots.map((slot) => ({ identifier: slot.identifier, enabled: slot.enabled ?? true }))

      const payload = {
        name: cleanedName,
        description: draft.description.trim(),
        is_default: draft.isDefault,
        sampling_params_json: sampling,
        prompts_json: nextSlots,
        prompt_order_json: nextOrder,
      }
      return editingPreset ? updateTavernPreset(editingPreset.id, payload) : createTavernPreset(payload)
    },
    onSuccess: async (saved) => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.presets() })
      toast.success(editingPreset ? `已更新预设「${saved.name}」` : `已创建个人预设「${saved.name}」`)
      setEditorOpen(false)
      setEditingPreset(null)
    },
    onError: (err) => toast.error(extractErrorMessage(err, '保存预设失败')),
  })

  const deletePresetMutation = useMutation({
    mutationFn: (presetId: string) => deleteTavernPreset(presetId),
    onSuccess: async (_, presetId) => {
      if (activePresetId === presetId) {
        await onSelectPreset(null)
      }
      await queryClient.invalidateQueries({ queryKey: queryKeys.presets() })
      toast.success('已删除个人预设')
      setDeleteTarget(null)
    },
    onError: (err) => toast.error(extractErrorMessage(err, '删除预设失败')),
  })

  const handleSelect = async (presetId: string | null, label: string) => {
    setSelectingId(presetId ?? '__clear__')
    try {
      await onSelectPreset(presetId)
      toast.success(presetId ? `已切换当前会话预设为「${label}」` : '已恢复会话默认预设')
    } catch (err) {
      toast.error(extractErrorMessage(err, '切换会话预设失败'))
    } finally {
      setSelectingId(null)
    }
  }

  const openCreateEditor = () => {
    setEditingPreset(null)
    setDraft(createInitialDraft(null))
    setEditorOpen(true)
  }

  const openEditEditor = (preset: ApiSchema<'TavernPresetData'>) => {
    setEditingPreset(preset)
    setDraft(createInitialDraft(preset))
    setEditorOpen(true)
  }

  const handleSaveSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    savePresetMutation.mutate()
  }

  const renderPresetCard = (preset: ApiSchema<'TavernPresetData'>) => {
    const isSelected = activePresetId === preset.id
    const isSystem = preset.scope === 'system'
    const sampling = preset.sampling_params_json

    return (
      <div
        key={preset.id}
        className={cn(
          'rounded-2xl border p-3.5 transition-colors',
          isSelected ? 'border-amber-400/40 bg-amber-500/[0.06]' : 'border-white/[0.08] bg-[#121216]',
        )}
      >
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="truncate text-sm font-semibold text-[var(--naro-text)]">{preset.name}</span>
          {isSelected ? <Badge tone="amber">当前生效</Badge> : null}
          {isSystem ? (
            <Badge tone="outline">
              <Lock className="h-3 w-3" aria-hidden="true" />
              只读
            </Badge>
          ) : null}
          {preset.is_default ? <Badge tone="neutral">默认</Badge> : null}
        </div>
        {preset.description ? (
          <p className="mt-1 mb-0 line-clamp-2 text-xs text-[var(--naro-text-muted)]">{preset.description}</p>
        ) : null}
        <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] tabular-nums text-[var(--naro-text-secondary)]">
          <span>Temp {sampling?.temperature ?? 0.85}</span>
          <span>·</span>
          <span>Top-P {sampling?.top_p ?? 0.95}</span>
          <span>·</span>
          <span>Max {sampling?.max_tokens ?? 2048}</span>
          <span>·</span>
          <span>{preset.prompts_json?.length ?? 0} 槽位</span>
        </div>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-2.5">
          <Button
            variant={isSelected ? 'ghost' : 'primary'}
            size="sm"
            loading={selectingId === preset.id}
            onClick={() => {
              void handleSelect(isSelected ? null : preset.id, preset.name)
            }}
          >
            {isSelected ? (
              <>
                <Check className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />
                取消绑定
              </>
            ) : (
              '设为当前预设'
            )}
          </Button>

          {!isSystem ? (
            <div className="flex items-center gap-1.5">
              <Button
                variant="subtle"
                size="sm"
                aria-label={`编辑预设 ${preset.name}`}
                onClick={() => openEditEditor(preset)}
              >
                <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                编辑
              </Button>
              <Button
                variant="danger"
                size="sm"
                aria-label={`删除预设 ${preset.name}`}
                onClick={() => setDeleteTarget(preset)}
              >
                <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                删除
              </Button>
            </div>
          ) : null}
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-4" data-session-id={sessionId}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sliders className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
          <h3 className="m-0 text-xs font-semibold tracking-wide text-[var(--naro-text)]">酒馆预设库</h3>
        </div>
        <Button variant="amber" size="sm" onClick={openCreateEditor}>
          <Plus className="h-3.5 w-3.5" aria-hidden="true" />
          新建预设
        </Button>
      </div>

      {presetsQuery.isLoading ? (
        <div className="flex flex-col gap-2.5">
          <Skeleton className="h-20 w-full" />
          <Skeleton className="h-20 w-full" />
        </div>
      ) : systemPresets.length === 0 && userPresets.length === 0 ? (
        <EmptyState
          icon={<Sliders className="h-5 w-5" aria-hidden="true" />}
          title="暂无可用酒馆预设"
          description="创建您的第一个个人采样与提示词预设，随时切换叙事风格。"
          className="py-8"
        />
      ) : (
        <>
          <section aria-label="系统预设" className="flex flex-col gap-2">
            <h4 className="m-0 text-xs font-medium text-[var(--naro-text-muted)]">
              系统预设（只读 · {systemPresets.length}）
            </h4>
            {systemPresets.length === 0 ? (
              <p className="m-0 text-xs text-[var(--naro-text-muted)]">暂无系统预设。</p>
            ) : (
              systemPresets.map(renderPresetCard)
            )}
          </section>

          <section aria-label="我的预设" className="flex flex-col gap-2">
            <h4 className="m-0 text-xs font-medium text-[var(--naro-text-muted)]">
              我的预设（可编辑 · {userPresets.length}）
            </h4>
            {userPresets.length === 0 ? (
              <p className="m-0 rounded-xl border border-dashed border-white/[0.08] px-3 py-4 text-center text-xs text-[var(--naro-text-muted)]">
                尚未创建个人预设，点击右上角「新建预设」开始配置。
              </p>
            ) : (
              userPresets.map(renderPresetCard)
            )}
          </section>
        </>
      )}

      <TavernRegexSandbox />

      <AdaptiveSheet
        open={editorOpen}
        onOpenChange={setEditorOpen}
        title={editingPreset ? '编辑个人酒馆预设' : '新建个人酒馆预设'}
        description="配置核心采样参数与提示词主槽位，保存后持久化至个人预设库。"
      >
        <form onSubmit={handleSaveSubmit} noValidate className="flex flex-col gap-3.5">
          <div className="flex flex-col gap-1.5">
            <FieldLabel htmlFor="preset-name" required>
              预设名称
            </FieldLabel>
            <Input
              id="preset-name"
              value={draft.name}
              maxLength={120}
              placeholder="如：暗夜慢热叙事"
              onChange={(e) => setDraft((prev) => ({ ...prev, name: e.target.value }))}
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <FieldLabel htmlFor="preset-desc">风格说明</FieldLabel>
            <Input
              id="preset-desc"
              value={draft.description}
              maxLength={2000}
              placeholder="简述适合的叙事题材与文风特征"
              onChange={(e) => setDraft((prev) => ({ ...prev, description: e.target.value }))}
            />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="flex flex-col gap-1.5">
              <FieldLabel htmlFor="preset-temp" hint="0-2">
                Temperature
              </FieldLabel>
              <Input
                id="preset-temp"
                type="number"
                step="0.01"
                min={0}
                max={2}
                value={draft.temperature}
                onChange={(e) => setDraft((prev) => ({ ...prev, temperature: e.target.value }))}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <FieldLabel htmlFor="preset-top-p" hint="0-1">
                Top-P
              </FieldLabel>
              <Input
                id="preset-top-p"
                type="number"
                step="0.01"
                min={0}
                max={1}
                value={draft.topP}
                onChange={(e) => setDraft((prev) => ({ ...prev, topP: e.target.value }))}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <FieldLabel htmlFor="preset-max-tokens" hint="16-32768">
                Max Tokens
              </FieldLabel>
              <Input
                id="preset-max-tokens"
                type="number"
                step="1"
                min={16}
                max={32768}
                value={draft.maxTokens}
                onChange={(e) => setDraft((prev) => ({ ...prev, maxTokens: e.target.value }))}
              />
            </div>
          </div>

          <div className="flex flex-col gap-1.5">
            <FieldLabel htmlFor="preset-main-prompt" hint="核心系统槽位内容">
              主提示词槽位概要
            </FieldLabel>
            <Textarea
              id="preset-main-prompt"
              rows={5}
              value={draft.mainPrompt}
              placeholder="输入系统叙事基调指令（支持 {{char}} / {{user}} 宏）…"
              onChange={(e) => setDraft((prev) => ({ ...prev, mainPrompt: e.target.value }))}
            />
          </div>

          <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-[var(--naro-text-secondary)]">
            <input
              type="checkbox"
              checked={draft.isDefault}
              onChange={(e) => setDraft((prev) => ({ ...prev, isDefault: e.target.checked }))}
              className="h-4 w-4 rounded accent-[var(--naro-amber)]"
            />
            设为个人默认预设
          </label>

          <div className="flex items-center justify-end gap-2 pt-2">
            <Button variant="ghost" size="md" onClick={() => setEditorOpen(false)}>
              取消
            </Button>
            <Button type="submit" variant="primary" size="md" loading={savePresetMutation.isPending}>
              {editingPreset ? '保存修改' : '创建预设'}
            </Button>
          </div>
        </form>
      </AdaptiveSheet>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null)
        }}
        title="确认删除个人预设"
        description={`确定要删除个人预设「${deleteTarget?.name ?? ''}」吗？若当前会话正绑定该预设，将自动恢复默认配置。`}
        confirmLabel="确认删除"
        destructive
        loading={deletePresetMutation.isPending}
        onConfirm={() => {
          if (!deleteTarget) return
          deletePresetMutation.mutate(deleteTarget.id)
        }}
      />
    </div>
  )
}
