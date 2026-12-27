import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, GitBranch, PanelRightClose, PanelRightOpen, SlidersHorizontal } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { EmptyState, Skeleton } from '@/components/primitives/Card'
import { ModelSelectorSheet } from '@/features/chat-workbench/inspector/ModelSelectorSheet'
import { SessionPickerLanding } from '@/features/chat-workbench/SessionPickerLanding'
import { ChatComposerBar } from '@/features/chat-workbench/stream/ChatComposerBar'
import { ChatStreamCanvas } from '@/features/chat-workbench/stream/ChatStreamCanvas'
import { MediaAudioBar } from '@/features/chat-workbench/stream/MediaAudioBar'
import { UnifiedInspectorDock } from '@/features/chat-workbench/UnifiedInspectorDock'
import { WorkbenchMessageDialogs } from '@/features/chat-workbench/WorkbenchMessageDialogs'
import { fetchChatSessionDetail, updateChatSession } from '@/services/chatSessionApi'
import {
  deleteSessionMessage,
  fetchPublicLLMModels,
  fetchSessionMessages,
  fetchTTSVoices,
  forkSessionBranch,
  truncateSessionBranch,
  updateControlPanel,
} from '@/services/chatWorkbenchApi'
import { extractErrorMessage } from '@/services/http'
import { appQueryClient } from '@/services/queryClient'
import { queryKeys } from '@/services/queryKeys'
import { useAuthStore } from '@/stores/authStore'
import { useChatRuntimeStore } from '@/stores/chatRuntimeStore'
import { type BackdropDimmerLevel, type InspectorTab, useUiStore } from '@/stores/uiStore'
import type { ApiSchema } from '@/types/api'
import { loadSessionMessagesSnapshot, saveSessionMessagesSnapshot } from '@/utils/chatSnapshotCache'
import { cn } from '@/utils/cn'
import { createIdempotencyKey } from '@/utils/idempotency'

const BACKDROP_DIMMER_CLASSES: Record<BackdropDimmerLevel, string> = {
  soft: 'bg-[#09090b]/70',
  balanced: 'bg-[#09090b]/82',
  deep: 'bg-[#09090b]/92',
}

const DIALOG_ERROR_FALLBACK = { fork: '创建分支失败', truncate: '分支回溯失败', delete: '删除消息失败' } as const

type ActiveMessageDialog =
  | { kind: 'fork'; targetId: string; name: string }
  | { kind: 'truncate'; targetId: string }
  | { kind: 'delete'; targetId: string }
  | null

function resolveCharacterBackdropUrl(character: ApiSchema<'ChatSessionDetailData'>['character']): string | null {
  if (!character) return null
  const withBanner = character as ApiSchema<'CharacterBriefData'> & { banner_url?: string | null }
  return withBanner.banner_url?.trim() || character.avatar_url?.trim() || null
}

/**
 * 叙梦 Naro C 端三栏剧场对话工作台主入口（`/chat` 与 `/chat/:sessionId`）。
 * 整合剧场沉浸背景遮罩、虚拟化阅读流、三段短事务 SSE 推流与中止、TTS/BGM 音轨及右侧可拖拽 Inspector。
 */
export function ChatWorkbenchPage() {
  const { sessionId } = useParams<{ sessionId?: string }>()
  const navigate = useNavigate()
  const user = useAuthStore((s) => s.user)
  const inspectorOpen = useUiStore((s) => s.inspectorOpen)
  const backdropDimmer = useUiStore((s) => s.preferences.backdropDimmer)
  const { toggleInspectorOpen, setInspectorOpen, setInspectorTab, setPreferencesOpen } = useUiStore.getState()
  const startStream = useChatRuntimeStore((s) => s.startStream)
  const stopActiveStream = useChatRuntimeStore((s) => s.stopActiveStream)
  const lastDoneEvent = useChatRuntimeStore((s) => (s.activeSessionId === sessionId ? s.lastDoneEvent : null))
  const lastAutoSpokenMsgIdRef = useRef<string | null>(
    useChatRuntimeStore.getState().lastDoneEvent?.assistant_message_id ?? null,
  )
  const [snapshotMessages, setSnapshotMessages] = useState<ApiSchema<'ChatMessageData'>[]>([])
  const [modelSheetOpen, setModelSheetOpen] = useState(false)
  const [speakingText, setSpeakingText] = useState<string | null>(null)
  const [selectedVoice, setSelectedVoice] = useState('zh-CN-XiaoxiaoNeural')
  const [bgmEnabled, setBgmEnabled] = useState(true)
  const [dialog, setDialog] = useState<ActiveMessageDialog>(null)
  const [dialogBusy, setDialogBusy] = useState(false)

  // 组件卸载或切换会话时立即中止未完成 SSE 连接并清理本会话朗读态
  useEffect(() => {
    const activeSid = sessionId
    setSpeakingText(null)
    lastAutoSpokenMsgIdRef.current = useChatRuntimeStore.getState().lastDoneEvent?.assistant_message_id ?? null
    return () => {
      if (activeSid) void useChatRuntimeStore.getState().stopActiveStream()
    }
  }, [sessionId])

  const queryEnabled = Boolean(sessionId && user)
  const detailQuery = useQuery({
    queryKey: queryKeys.sessionDetail(sessionId ?? ''),
    queryFn: ({ signal }) => fetchChatSessionDetail(sessionId!, signal),
    enabled: queryEnabled,
  })
  const activeBranchId = detailQuery.data?.active_branch_id ?? null
  const messagesQuery = useQuery({
    queryKey: queryKeys.sessionMessages(sessionId ?? '', activeBranchId),
    queryFn: ({ signal }) => fetchSessionMessages(sessionId!, activeBranchId, signal),
    enabled: Boolean(queryEnabled && detailQuery.data),
  })
  const modelsQuery = useQuery({
    queryKey: queryKeys.llmModels(),
    queryFn: ({ signal }) => fetchPublicLLMModels(signal),
    enabled: queryEnabled,
  })
  const voicesQuery = useQuery({
    queryKey: queryKeys.ttsVoices(),
    queryFn: ({ signal }) => fetchTTSVoices(signal),
    enabled: queryEnabled,
  })

  // 同步控制面板中的默认音色与背景音偏好
  useEffect(() => {
    const panel = detailQuery.data?.control_panel
    if (!panel) return
    if (panel.tts_voice) setSelectedVoice(panel.tts_voice)
    if (typeof panel.bgm_enabled === 'boolean') setBgmEnabled(panel.bgm_enabled)
  }, [detailQuery.data?.control_panel])

  // 加载 IndexedDB 增量快照加速二次进入首帧呈现
  useEffect(() => {
    if (!sessionId) return setSnapshotMessages([])
    let active = true
    void loadSessionMessagesSnapshot(sessionId, activeBranchId).then((snap) => {
      if (active && snap) setSnapshotMessages(snap.messages)
    })
    return () => {
      active = false
    }
  }, [sessionId, activeBranchId])

  // 服务端真实消息回传后覆盖并写入增量快照
  useEffect(() => {
    if (!sessionId || !messagesQuery.data) return
    const items = messagesQuery.data.messages ?? []
    setSnapshotMessages(items)
    void saveSessionMessagesSnapshot(sessionId, messagesQuery.data.branch_id, items)
  }, [sessionId, messagesQuery.data])

  const invalidateSessionCaches = useCallback(async () => {
    if (!sessionId) return
    await Promise.all([
      appQueryClient.invalidateQueries({ queryKey: queryKeys.sessionDetail(sessionId) }),
      appQueryClient.invalidateQueries({ queryKey: queryKeys.sessionMessages(sessionId) }),
      appQueryClient.invalidateQueries({ queryKey: queryKeys.sessionTree(sessionId) }),
      appQueryClient.invalidateQueries({ queryKey: queryKeys.narrativeState(sessionId) }),
      appQueryClient.invalidateQueries({ queryKey: queryKeys.wallet() }),
    ])
  }, [sessionId])

  const openInspector = (tab: InspectorTab) => {
    setInspectorTab(tab)
    setInspectorOpen(true)
  }

  const models = modelsQuery.data?.items ?? []
  const activeModel = models.find((m) => m.id === detailQuery.data?.model_id) ?? models[0] ?? null
  const branches = detailQuery.data?.branches ?? []
  const activeBranch = branches.find((b) => b.id === activeBranchId) ?? branches[0] ?? null
  const renderedMessages = messagesQuery.data?.messages ?? snapshotMessages

  // 新一轮 AI 回复流完成并落盘后，仅在用户开启自动朗读偏好时自动触发 TTS
  useEffect(() => {
    const targetId = lastDoneEvent?.assistant_message_id ?? null
    if (!targetId || lastAutoSpokenMsgIdRef.current === targetId) return
    if (!useUiStore.getState().preferences.autoPlayTts || lastDoneEvent?.finish_reason === 'aborted') {
      lastAutoSpokenMsgIdRef.current = targetId
      return
    }
    const targetMsg = renderedMessages.find((msg) => msg.id === targetId && msg.role === 'assistant')
    const text = targetMsg?.content?.trim()
    if (!text) return
    lastAutoSpokenMsgIdRef.current = targetId
    setSpeakingText(text)
  }, [lastDoneEvent, renderedMessages])

  const handleSendMessage = async (content: string) => {
    if (!sessionId) return
    await startStream({
      sessionId,
      request: {
        content,
        branch_id: activeBranchId,
        parent_message_id: renderedMessages.at(-1)?.id ?? null,
        model_id: detailQuery.data?.model_id ?? activeModel?.id ?? null,
        preset_id: detailQuery.data?.preset_id ?? null,
      },
      idempotencyKey: createIdempotencyKey('chat'),
      onFinished: invalidateSessionCaches,
    })
  }

  const patchSession = async (
    patch: ApiSchema<'UpdateSessionRequest'>,
    successMsg: string,
    errorFallback: string,
    onApplied?: () => void,
  ) => {
    if (!sessionId) return
    try {
      await updateChatSession(sessionId, patch)
      await appQueryClient.invalidateQueries({ queryKey: queryKeys.sessionDetail(sessionId) })
      onApplied?.()
      toast.success(successMsg)
    } catch (err) {
      toast.error(extractErrorMessage(err, errorFallback))
    }
  }

  const updateAudioPreference = (patch: { tts_voice?: string; bgm_enabled?: boolean }) => {
    if (patch.tts_voice !== undefined) setSelectedVoice(patch.tts_voice)
    if (patch.bgm_enabled !== undefined) setBgmEnabled(patch.bgm_enabled)
    if (!sessionId) return
    void updateControlPanel(sessionId, patch).catch(() => {
      // 偏好同步失败时不打断当前朗读播放
    })
  }

  const handleConfirmDialog = async () => {
    if (!sessionId || !dialog) return
    if (dialog.kind === 'truncate' && !activeBranchId) return
    setDialogBusy(true)
    try {
      let successMsg = '消息已删除'
      if (dialog.kind === 'fork') {
        const name = dialog.name.trim() || '新支线剧情'
        await forkSessionBranch(sessionId, { from_message_id: dialog.targetId, name, switch_to_new: true })
        successMsg = `已创建并切换至分支「${name}」`
      } else if (dialog.kind === 'truncate') {
        const res = await truncateSessionBranch(sessionId, activeBranchId!, { keep_until_message_id: dialog.targetId })
        successMsg = `已回溯至目标节点，清理 ${res.deleted_count ?? 0} 条后续分支消息`
      } else {
        await deleteSessionMessage(sessionId, dialog.targetId)
      }
      setDialog(null)
      await invalidateSessionCaches()
      toast.success(successMsg)
    } catch (err) {
      toast.error(extractErrorMessage(err, DIALOG_ERROR_FALLBACK[dialog.kind]))
    } finally {
      setDialogBusy(false)
    }
  }

  if (!sessionId || !user) return <SessionPickerLanding />

  if (detailQuery.isPending) {
    return (
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-4 py-4">
        <Skeleton className="h-14 w-full rounded-2xl" />
        <Skeleton className="h-96 w-full rounded-2xl" />
        <Skeleton className="h-24 w-full rounded-2xl" />
      </div>
    )
  }

  if (detailQuery.isError || !detailQuery.data) {
    return (
      <div className="mx-auto max-w-2xl py-10">
        <EmptyState
          title="无法载入对话会话"
          description={extractErrorMessage(detailQuery.error, '该会话不存在或无权访问')}
          action={
            <div className="flex items-center gap-2">
              <Button variant="ghost" size="md" onClick={() => navigate('/chat')}>
                返回会话列表
              </Button>
              <Button variant="primary" size="md" onClick={() => void detailQuery.refetch()}>
                重新加载
              </Button>
            </div>
          }
        />
      </div>
    )
  }

  const session = detailQuery.data
  const characterName = session.character?.name || session.title || '叙梦角色'
  const backdropUrl = resolveCharacterBackdropUrl(session.character)
  const InspectorIcon = inspectorOpen ? PanelRightClose : PanelRightOpen
  const activeModelCost = activeModel
    ? `${activeModel.cost_per_turn} ${activeModel.currency === 'moon' ? '月华' : '星元'}/轮`
    : undefined

  const handleExitSession = () => {
    void stopActiveStream()
    navigate('/chat')
  }

  return (
    <div className="relative flex h-[calc(100dvh-7.5rem)] min-h-[520px] w-full min-w-0 overflow-hidden rounded-2xl border border-white/[0.08] bg-[#0b0b0f] md:h-[calc(100dvh-3rem)]">
      {backdropUrl ? (
        <div
          aria-hidden="true"
          data-backdrop-dimmer={backdropDimmer}
          className="pointer-events-none absolute inset-0 z-0 overflow-hidden"
        >
          <img
            src={backdropUrl}
            alt=""
            className="h-full w-full scale-110 object-cover object-center opacity-55 blur-2xl saturate-125"
          />
          <div
            className={cn('absolute inset-0 transition-colors duration-300', BACKDROP_DIMMER_CLASSES[backdropDimmer])}
          />
          <div className="absolute inset-0 bg-gradient-to-b from-[#09090b]/35 via-transparent to-[#09090b]/80" />
        </div>
      ) : null}

      <div className="relative z-10 flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.08] bg-[#101015]/90 px-3.5 py-2.5 backdrop-blur-md">
          <div className="flex min-w-0 items-center gap-2.5">
            <Button variant="subtle" size="icon" aria-label="返回会话列表" onClick={handleExitSession}>
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            </Button>
            <div className="min-w-0 flex flex-col">
              <div className="flex items-center gap-2">
                <h1 className="m-0 truncate text-sm font-semibold text-[var(--naro-text)]">{characterName}</h1>
                {activeBranch ? (
                  <Button
                    variant="subtle"
                    size="sm"
                    className="h-6 rounded-full border border-amber-400/25 bg-[var(--naro-amber-soft)] px-2 text-[11px] text-[var(--naro-amber-bright)]"
                    onClick={() => openInspector('tree')}
                  >
                    <GitBranch className="h-3 w-3" aria-hidden="true" />
                    <span className="max-w-28 truncate">{activeBranch.name}</span>
                  </Button>
                ) : null}
              </div>
              <span className="truncate text-[11px] text-[var(--naro-text-muted)]">
                {session.title || '沉浸式剧场模式'}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-1.5">
            <MediaAudioBar
              sessionId={session.id}
              voices={voicesQuery.data?.items ?? []}
              selectedVoice={selectedVoice}
              bgmEnabled={bgmEnabled}
              speakingText={speakingText}
              onClearSpeaking={() => setSpeakingText(null)}
              onSelectVoice={(voiceId) => updateAudioPreference({ tts_voice: voiceId })}
              onToggleBgm={(enabled) => updateAudioPreference({ bgm_enabled: enabled })}
            />
            <Button
              variant="ghost"
              size="icon"
              aria-label="对话阅读偏好"
              title="对话阅读偏好"
              className="h-8 w-8 rounded-lg"
              onClick={() => setPreferencesOpen(true)}
            >
              <SlidersHorizontal className="h-4 w-4" aria-hidden="true" />
            </Button>
            <Button variant="ghost" size="sm" onClick={toggleInspectorOpen}>
              <InspectorIcon className="h-4 w-4" aria-hidden="true" />
              <span className="hidden sm:inline">{inspectorOpen ? '收起工作台' : '工作台'}</span>
            </Button>
          </div>
        </header>

        <div className="min-h-0 flex-1 overflow-hidden">
          <ChatStreamCanvas
            sessionId={session.id}
            characterName={characterName}
            characterAvatarUrl={session.character?.avatar_url}
            userName={session.control_panel?.user_name || user.username}
            messages={renderedMessages}
            isLoading={messagesQuery.isPending && renderedMessages.length === 0}
            onForkFromMessage={(targetId) =>
              setDialog({ kind: 'fork', targetId, name: `支线 ${(session.branches?.length ?? 1) + 1}` })
            }
            onTruncateUntilMessage={(targetId) => setDialog({ kind: 'truncate', targetId })}
            onDeleteMessage={(targetId) => setDialog({ kind: 'delete', targetId })}
            onSpeakMessage={(msg) => setSpeakingText(msg.content ?? '')}
            onInspectWorldbook={() => openInspector('worldbook')}
            onRetryLastPrompt={(prompt) => void handleSendMessage(prompt)}
          />
        </div>

        <div className="border-t border-white/[0.08] bg-[#0e0e13]/90 px-3 py-2.5 backdrop-blur-md md:px-5">
          <div className="mx-auto w-full max-w-[855px]">
            <ChatComposerBar
              sessionId={session.id}
              activeModelName={activeModel?.display_name ?? '默认模型'}
              activeModelCost={activeModelCost}
              onSend={handleSendMessage}
              onOpenModelSelector={() => setModelSheetOpen(true)}
              onOpenInspector={() => openInspector('state')}
            />
          </div>
        </div>
      </div>

      <UnifiedInspectorDock
        sessionId={session.id}
        characterId={session.character_id}
        characterBrief={session.character}
        mountedWorldbookIds={session.mounted_worldbook_ids ?? []}
        activePresetId={session.preset_id ?? null}
        onUpdateMountedIds={(ids) =>
          patchSession({ mounted_worldbook_ids: ids }, '会话挂载世界书已更新', '更新世界书挂载失败')
        }
        onSelectPreset={(id) =>
          patchSession({ preset_id: id }, id ? '已切换会话酒馆预设' : '已恢复默认酒馆预设', '更新酒馆预设失败')
        }
        onBranchChanged={() => void invalidateSessionCaches()}
      />

      <ModelSelectorSheet
        open={modelSheetOpen}
        onOpenChange={setModelSheetOpen}
        selectedModelId={session.model_id ?? activeModel?.id ?? null}
        onSelectModel={(model) =>
          void patchSession({ model_id: model.id }, `已切换模型为 ${model.display_name}`, '切换模型失败', () =>
            setModelSheetOpen(false),
          )
        }
      />

      <WorkbenchMessageDialogs
        forkTargetId={dialog?.kind === 'fork' ? dialog.targetId : null}
        forkName={dialog?.kind === 'fork' ? dialog.name : ''}
        forking={dialogBusy && dialog?.kind === 'fork'}
        onChangeForkName={(name) => setDialog((d) => (d?.kind === 'fork' ? { ...d, name } : d))}
        onCloseFork={() => setDialog(null)}
        onConfirmFork={handleConfirmDialog}
        truncateTargetId={dialog?.kind === 'truncate' ? dialog.targetId : null}
        truncating={dialogBusy && dialog?.kind === 'truncate'}
        onCloseTruncate={() => setDialog(null)}
        onConfirmTruncate={handleConfirmDialog}
        deleteTargetId={dialog?.kind === 'delete' ? dialog.targetId : null}
        deleting={dialogBusy && dialog?.kind === 'delete'}
        onCloseDelete={() => setDialog(null)}
        onConfirmDelete={handleConfirmDialog}
      />
    </div>
  )
}
