import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { AlertTriangle, RefreshCw, Save, ShieldAlert, SlidersHorizontal, UserCog } from 'lucide-react'
import { useEffect, useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { Badge, EmptyState, Skeleton } from '@/components/primitives/Card'
import { FieldLabel, Input, Textarea } from '@/components/primitives/Input'
import {
  ControlMemorySection,
  type MemoryBlockDraft,
  type TextReplacementDraft,
} from '@/features/chat-workbench/inspector/ControlMemorySection'
import { ControlVariablesSection } from '@/features/chat-workbench/inspector/ControlVariablesSection'
import {
  type ControlVariableValue,
  DEFAULT_CONTROL_VARIABLES_MAP,
} from '@/features/chat-workbench/inspector/controlVariablesMeta'
import { fetchControlPanel, updateControlPanel } from '@/services/chatWorkbenchApi'
import { ApiBusinessError, extractErrorMessage } from '@/services/http'
import { queryKeys } from '@/services/queryKeys'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'

type EditorSectionKey = 'persona' | 'variables' | 'memory'

interface ControlPanelDraft {
  userName: string
  userPersona: string
  customPrompt: string
  variables: Record<string, ControlVariableValue>
  memoryBlocks: MemoryBlockDraft[]
  textReplacements: TextReplacementDraft[]
  bgmEnabled: boolean
  ttsVoice: string
}

const SECTION_TABS: ReadonlyArray<{ key: EditorSectionKey; label: string }> = [
  { key: 'persona', label: '玩家与指令' },
  { key: 'variables', label: '38 项变量' },
  { key: 'memory', label: '记忆与词表' },
]

let localUidSeq = 1
function createLocalUid(): string {
  return `cp_${localUidSeq++}`
}

function isVersionConflictError(error: unknown): boolean {
  if (error instanceof ApiBusinessError) {
    return error.status === 409 || error.code === 409
  }
  return axios.isAxiosError(error) && error.response?.status === 409
}

function buildDraftFromData(data: ApiSchema<'ControlPanelData'>): ControlPanelDraft {
  return {
    userName: data.user_name ?? '旅人',
    userPersona: data.user_persona ?? '',
    customPrompt: data.custom_prompt ?? '',
    variables: {
      ...DEFAULT_CONTROL_VARIABLES_MAP,
      ...(data.variables ?? {}),
    },
    memoryBlocks: (data.memory_blocks ?? []).map((item) => ({
      id: item.id?.trim() || createLocalUid(),
      title: item.title ?? '',
      content: item.content ?? '',
      enabled: item.enabled ?? true,
      priority: item.priority ?? 100,
    })),
    textReplacements: (data.text_replacements ?? []).map((rule) => ({
      uid: createLocalUid(),
      pattern: rule.pattern ?? '',
      replacement: rule.replacement ?? '',
      scope: rule.scope ?? 'both',
      is_regex: rule.is_regex ?? false,
      enabled: rule.enabled ?? true,
    })),
    bgmEnabled: data.bgm_enabled ?? true,
    ttsVoice: data.tts_voice ?? '',
  }
}

export interface ControlPanelEditorProps {
  sessionId: string
}

/**
 * 38 变量主控台、玩家人设、长期记忆块与词表替换规则编辑器。
 * 支持乐观锁版本冲突检测与刷新恢复，提交后自动同步 Query 缓存。
 */
export function ControlPanelEditor({ sessionId }: ControlPanelEditorProps) {
  const queryClient = useQueryClient()
  const [activeSection, setActiveSection] = useState<EditorSectionKey>('persona')
  const [draft, setDraft] = useState<ControlPanelDraft | null>(null)
  const [dirty, setDirty] = useState(false)
  const [conflictDetected, setConflictDetected] = useState(false)

  const panelQuery = useQuery({
    queryKey: queryKeys.controlPanel(sessionId),
    queryFn: ({ signal }) => fetchControlPanel(sessionId, signal),
    enabled: Boolean(sessionId),
  })

  useEffect(() => {
    if (!panelQuery.data) return
    setDraft(buildDraftFromData(panelQuery.data))
    setDirty(false)
    setConflictDetected(false)
  }, [panelQuery.data])

  const handleRefresh = async () => {
    const result = await panelQuery.refetch()
    if (result.data) {
      setDraft(buildDraftFromData(result.data))
      setDirty(false)
      setConflictDetected(false)
    }
  }

  const saveMutation = useMutation({
    mutationFn: (payload: ApiSchema<'ControlPanelUpdateRequest'>) => updateControlPanel(sessionId, payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(queryKeys.controlPanel(sessionId), updated)
      void queryClient.invalidateQueries({ queryKey: queryKeys.sessionDetail(sessionId) })
      setDraft(buildDraftFromData(updated))
      setDirty(false)
      setConflictDetected(false)
      toast.success('主控配置已保存')
    },
    onError: (err) => {
      if (isVersionConflictError(err)) {
        setConflictDetected(true)
        toast.error('主控台版本冲突，请先刷新获取最新配置后再保存')
        return
      }
      toast.error(extractErrorMessage(err, '保存主控配置失败'))
    },
  })

  const updateDraft = (updater: (prev: ControlPanelDraft) => ControlPanelDraft) => {
    setDraft((prev) => (prev ? updater(prev) : prev))
    setDirty(true)
  }

  const handleSave = () => {
    if (!draft || !panelQuery.data) return
    if (!draft.userName.trim()) {
      toast.error('玩家称呼不能为空')
      setActiveSection('persona')
      return
    }
    if (draft.memoryBlocks.some((block) => !block.content.trim())) {
      toast.error('存在正文为空的长期记忆块，请补充正文或删除空条目')
      setActiveSection('memory')
      return
    }
    if (draft.textReplacements.some((rule) => !rule.pattern.trim())) {
      toast.error('存在匹配模式为空的词表替换规则，请补充或删除空条目')
      setActiveSection('memory')
      return
    }

    saveMutation.mutate({
      user_name: draft.userName.trim(),
      user_persona: draft.userPersona,
      custom_prompt: draft.customPrompt,
      variables: draft.variables,
      memory_blocks: draft.memoryBlocks.map((block) => ({
        id: block.id,
        title: block.title.trim(),
        content: block.content.trim(),
        enabled: block.enabled,
        priority: block.priority,
      })),
      text_replacements: draft.textReplacements.map(({ uid: _uid, ...rule }) => ({
        ...rule,
        pattern: rule.pattern.trim(),
      })),
      bgm_enabled: draft.bgmEnabled,
      tts_voice: draft.ttsVoice,
      expected_version: panelQuery.data.version,
    })
  }

  if (panelQuery.isPending || (!draft && !panelQuery.isError)) {
    return (
      <div className="flex flex-col gap-3">
        <Skeleton className="h-9 w-full" />
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-28 w-full" />
      </div>
    )
  }

  if (panelQuery.isError || !panelQuery.data || !draft) {
    return (
      <EmptyState
        icon={<ShieldAlert className="h-5 w-5" aria-hidden="true" />}
        title="主控台配置加载失败"
        description={extractErrorMessage(panelQuery.error, '暂时无法加载当前会话的主控台配置。')}
        action={
          <Button variant="ghost" size="sm" onClick={() => void handleRefresh()}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            重新加载
          </Button>
        }
      />
    )
  }

  return (
    <div className="flex flex-col gap-3.5">
      <div className="flex items-center justify-between gap-2 rounded-xl border border-white/[0.08] bg-white/[0.02] px-3 py-2">
        <div className="flex items-center gap-2">
          <SlidersHorizontal className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
          <span className="text-xs font-semibold text-[var(--naro-text)]">主控配置</span>
          <Badge tone="outline" className="tabular-nums">
            v{panelQuery.data.version ?? 1}
          </Badge>
          {dirty ? <Badge tone="amber">未保存</Badge> : null}
        </div>
        <Button
          variant="subtle"
          size="sm"
          loading={panelQuery.isFetching}
          aria-label="刷新主控配置"
          onClick={() => void handleRefresh()}
          className="h-7 px-2 text-xs"
        >
          {!panelQuery.isFetching ? <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" /> : null}
          刷新
        </Button>
      </div>

      {conflictDetected ? (
        <div
          role="alert"
          className="flex flex-col gap-2 rounded-xl border border-red-400/35 bg-[var(--naro-danger-soft)] p-3 text-xs text-[var(--naro-danger)]"
        >
          <div className="flex items-center gap-1.5 font-semibold">
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>检测到乐观锁版本冲突</span>
          </div>
          <p className="m-0 leading-relaxed text-[var(--naro-text-secondary)]">
            该会话的主控台已被其他请求更新，请刷新获取最新配置后重新保存。
          </p>
          <div>
            <Button variant="ghost" size="sm" onClick={() => void handleRefresh()} className="h-7 text-xs">
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              刷新最新配置
            </Button>
          </div>
        </div>
      ) : null}

      <div
        role="tablist"
        aria-label="主控台配置分组"
        className="grid grid-cols-3 gap-1.5 rounded-xl border border-white/[0.08] bg-[#0d0d12] p-1"
      >
        {SECTION_TABS.map((tab) => {
          const active = activeSection === tab.key
          return (
            <Button
              key={tab.key}
              role="tab"
              aria-selected={active}
              variant={active ? 'ghost' : 'subtle'}
              size="sm"
              onClick={() => setActiveSection(tab.key)}
              className={cn(
                'h-8 px-2 text-xs',
                active && 'border-amber-400/45 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]',
              )}
            >
              {tab.label}
            </Button>
          )
        })}
      </div>

      {activeSection === 'persona' ? (
        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-1.5">
            <FieldLabel htmlFor="cp-user-name" required>
              玩家称呼
            </FieldLabel>
            <Input
              id="cp-user-name"
              value={draft.userName}
              maxLength={80}
              onChange={(e) => updateDraft((prev) => ({ ...prev, userName: e.target.value }))}
              placeholder="剧情中角色对你的称呼"
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <FieldLabel htmlFor="cp-user-persona" hint="最多 4000 字">
              玩家人设与背景
            </FieldLabel>
            <Textarea
              id="cp-user-persona"
              value={draft.userPersona}
              maxLength={4000}
              onChange={(e) => updateDraft((prev) => ({ ...prev, userPersona: e.target.value }))}
              placeholder="描述你在本场故事中的身份、性格、来历与外貌特征"
              className="min-h-24"
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <FieldLabel htmlFor="cp-custom-prompt" hint="追加至系统提示词">
              自定义系统提示词
            </FieldLabel>
            <Textarea
              id="cp-custom-prompt"
              value={draft.customPrompt}
              maxLength={8000}
              onChange={(e) => updateDraft((prev) => ({ ...prev, customPrompt: e.target.value }))}
              placeholder="输入额外文风约束、世界规则补充或叙事偏好"
              className="min-h-28"
            />
          </div>
          <div className="flex items-center justify-between rounded-xl border border-white/[0.08] bg-white/[0.02] p-3">
            <div className="flex items-center gap-2">
              <UserCog className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
              <span className="text-xs font-medium text-[var(--naro-text)]">环境背景音偏好</span>
            </div>
            <Button
              role="switch"
              aria-checked={draft.bgmEnabled}
              aria-label="环境背景音偏好"
              variant={draft.bgmEnabled ? 'amber' : 'ghost'}
              size="sm"
              onClick={() => updateDraft((prev) => ({ ...prev, bgmEnabled: !prev.bgmEnabled }))}
              className="h-7 px-2.5 text-xs"
            >
              {draft.bgmEnabled ? '已开启' : '已关闭'}
            </Button>
          </div>
        </div>
      ) : null}

      {activeSection === 'variables' ? (
        <ControlVariablesSection
          variables={draft.variables}
          onChangeVariable={(key, nextVal) =>
            updateDraft((prev) => ({ ...prev, variables: { ...prev.variables, [key]: nextVal } }))
          }
        />
      ) : null}

      {activeSection === 'memory' ? (
        <ControlMemorySection
          memoryBlocks={draft.memoryBlocks}
          textReplacements={draft.textReplacements}
          onAddMemoryBlock={() =>
            updateDraft((prev) => ({
              ...prev,
              memoryBlocks: [
                ...prev.memoryBlocks,
                { id: createLocalUid(), title: '', content: '', enabled: true, priority: 100 },
              ],
            }))
          }
          onUpdateMemoryBlock={(id, patch) =>
            updateDraft((prev) => ({
              ...prev,
              memoryBlocks: prev.memoryBlocks.map((item) => (item.id === id ? { ...item, ...patch } : item)),
            }))
          }
          onDeleteMemoryBlock={(id) =>
            updateDraft((prev) => ({
              ...prev,
              memoryBlocks: prev.memoryBlocks.filter((item) => item.id !== id),
            }))
          }
          onAddReplacement={() =>
            updateDraft((prev) => ({
              ...prev,
              textReplacements: [
                ...prev.textReplacements,
                { uid: createLocalUid(), pattern: '', replacement: '', scope: 'both', is_regex: false, enabled: true },
              ],
            }))
          }
          onUpdateReplacement={(uid, patch) =>
            updateDraft((prev) => ({
              ...prev,
              textReplacements: prev.textReplacements.map((item) => (item.uid === uid ? { ...item, ...patch } : item)),
            }))
          }
          onDeleteReplacement={(uid) =>
            updateDraft((prev) => ({
              ...prev,
              textReplacements: prev.textReplacements.filter((item) => item.uid !== uid),
            }))
          }
        />
      ) : null}

      <div className="sticky bottom-0 flex items-center justify-end gap-2 border-t border-white/[0.08] bg-[#0f0f13]/95 pt-3 backdrop-blur-md">
        <Button variant="primary" size="sm" loading={saveMutation.isPending} onClick={handleSave} className="w-full">
          <Save className="h-3.5 w-3.5" aria-hidden="true" />
          保存主控配置
        </Button>
      </div>
    </div>
  )
}
