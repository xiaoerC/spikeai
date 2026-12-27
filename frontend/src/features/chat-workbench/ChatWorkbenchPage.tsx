import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, GitBranch, PanelRightClose, PanelRightOpen } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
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
import { useUiStore } from '@/stores/uiStore'
import type { ApiSchema } from '@/types/api'
import { loadSessionMessagesSnapshot, saveSessionMessagesSnapshot } from '@/utils/chatSnapshotCache'
import { createIdempotencyKey } from '@/utils/idempotency'

/**
 * 叙梦 Naro C 端三栏剧场对话工作台主入口（`/chat` 与 `/chat/:sessionId`）。
 * 整合虚拟化阅读流、三段短事务 SSE 推流与中止、TTS/BGM 音轨与统一右侧可拖拽 Inspector。
 */
export function ChatWorkbenchPage() {
  const { sessionId } = useParams<{ sessionId?: string }>()
  const navigate = useNavigate()
  const user = useAuthStore((s) => s.user)

  const inspectorOpen = useUiStore((s) => s.inspectorOpen)
  const toggleInspectorOpen = useUiStore((s) => s.toggleInspectorOpen)
  const setInspectorOpen = useUiStore((s) => s.setInspectorOpen)
  const setInspectorTab = useUiStore((s) => s.setInspectorTab)

  const startStream = useChatRuntimeStore((s) => s.startStream)
  const stopActiveStream = useChatRuntimeStore((s) => s.stopActiveStream)

  const [snapshotMessages, setSnapshotMessages] = useState<ApiSchema<'ChatMessageData'>[]>([])
  const [modelSheetOpen, setModelSheetOpen] = useState(false)
  const [speakingText, setSpeakingText] = useState<string | null>(null)
  const [selectedVoice, setSelectedVoice] = useState('zh-CN-XiaoxiaoNeural')
  const [bgmEnabled, setBgmEnabled] = useState(true)
  const [forkTargetId, setForkTargetId] = useState<string | null>(null)
  const [forkName, setForkName] = useState('')
  const [forking, setForking] = useState(false)
  const [truncateTargetId, setTruncateTargetId] = useState<string | null>(null)
  const [truncating, setTruncating] = useState(false)
  const [deleteTargetId, setDeleteTargetId] = useState<string | null>(null)
  const [deleting, setDeleting] = useState(false)

  // 组件卸载或切换会话时立即中止未完成 SSE 连接，避免后台无意义消耗
  useEffect(() => {
    const activeSid = sessionId
    return () => {
      if (activeSid) {
        void useChatRuntimeStore.getState().stopActiveStream()
      }
    }
  }, [sessionId])

  const detailQuery = useQuery({
    queryKey: queryKeys.sessionDetail(sessionId ?? ''),
    queryFn: ({ signal }) => fetchChatSessionDetail(sessionId!, signal),
    enabled: Boolean(sessionId && user),
  })

  const activeBranchId = detailQuery.data?.active_branch_id ?? null

  const messagesQuery = useQuery({
    queryKey: queryKeys.sessionMessages(sessionId ?? '', activeBranchId),
    queryFn: ({ signal }) => fetchSessionMessages(sessionId!, activeBranchId, signal),
    enabled: Boolean(sessionId && user && detailQuery.data),
  })

  const modelsQuery = useQuery({
    queryKey: queryKeys.llmModels(),
    queryFn: ({ signal }) => fetchPublicLLMModels(signal),
    enabled: Boolean(sessionId && user),
  })

  const voicesQuery = useQuery({
    queryKey: queryKeys.ttsVoices(),
    queryFn: ({ signal }) => fetchTTSVoices(signal),
    enabled: Boolean(sessionId && user),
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
    let active = true
    if (!sessionId) {
      setSnapshotMessages([])
      return undefined
    }
    void loadSessionMessagesSnapshot(sessionId, activeBranchId).then((snap) => {
      if (active && snap) {
        setSnapshotMessages(snap.messages)
      }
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

  const activeModel = useMemo(() => {
    const list = modelsQuery.data?.items ?? []
    const currentId = detailQuery.data?.model_id
    return list.find((m) => m.id === currentId) ?? list[0] ?? null
  }, [modelsQuery.data?.items, detailQuery.data?.model_id])

  const activeBranch = useMemo(() => {
    const branches = detailQuery.data?.branches ?? []
    return branches.find((b) => b.id === activeBranchId) ?? branches[0] ?? null
  }, [detailQuery.data?.branches, activeBranchId])

  const renderedMessages = messagesQuery.data?.messages ?? snapshotMessages

  const handleSendMessage = async (content: string) => {
    if (!sessionId) return
    const lastMessage = renderedMessages[renderedMessages.length - 1]
    await startStream({
      sessionId,
      request: {
        content,
        branch_id: activeBranchId,
        parent_message_id: lastMessage?.id ?? null,
        model_id: detailQuery.data?.model_id ?? activeModel?.id ?? null,
        preset_id: detailQuery.data?.preset_id ?? null,
      },
      idempotencyKey: createIdempotencyKey('chat'),
      onFinished: async () => {
        await invalidateSessionCaches()
      },
    })
  }

  const handleSelectModel = async (model: ApiSchema<'PublicLLMModelItem'>) => {
    if (!sessionId) return
    try {
      await updateChatSession(sessionId, { model_id: model.id })
      await appQueryClient.invalidateQueries({ queryKey: queryKeys.sessionDetail(sessionId) })
      setModelSheetOpen(false)
      toast.success(`已切换模型为 ${model.display_name}`)
    } catch (err) {
      toast.error(extractErrorMessage(err, '切换模型失败'))
    }
  }

  const handleUpdateMountedWorldbooks = async (nextIds: string[]) => {
    if (!sessionId) return
    try {
      await updateChatSession(sessionId, { mounted_worldbook_ids: nextIds })
      await appQueryClient.invalidateQueries({ queryKey: queryKeys.sessionDetail(sessionId) })
      toast.success('会话挂载世界书已更新')
    } catch (err) {
      toast.error(extractErrorMessage(err, '更新世界书挂载失败'))
    }
  }

  const handleSelectPreset = async (presetId: string | null) => {
    if (!sessionId) return
    try {
      await updateChatSession(sessionId, { preset_id: presetId })
      await appQueryClient.invalidateQueries({ queryKey: queryKeys.sessionDetail(sessionId) })
      toast.success(presetId ? '已切换会话酒馆预设' : '已恢复默认酒馆预设')
    } catch (err) {
      toast.error(extractErrorMessage(err, '更新酒馆预设失败'))
    }
  }

  const handlePersistAudioPreference = async (patch: { tts_voice?: string; bgm_enabled?: boolean }) => {
    if (!sessionId) return
    try {
      await updateControlPanel(sessionId, patch)
    } catch {
      // 偏好同步失败时不打断当前朗读播放
    }
  }

  const handleConfirmFork = async () => {
    if (!sessionId || !forkTargetId) return
    const trimmed = forkName.trim() || '新支线剧情'
    setForking(true)
    try {
      await forkSessionBranch(sessionId, {
        from_message_id: forkTargetId,
        name: trimmed,
        switch_to_new: true,
      })
      setForkTargetId(null)
      setForkName('')
      await invalidateSessionCaches()
      toast.success(`已创建并切换至分支「${trimmed}」`)
    } catch (err) {
      toast.error(extractErrorMessage(err, '创建分支失败'))
    } finally {
      setForking(false)
    }
  }

  const handleConfirmTruncate = async () => {
    if (!sessionId || !activeBranchId || !truncateTargetId) return
    setTruncating(true)
    try {
      const res = await truncateSessionBranch(sessionId, activeBranchId, {
        keep_until_message_id: truncateTargetId,
      })
      setTruncateTargetId(null)
      await invalidateSessionCaches()
      toast.success(`已回溯至目标节点，清理 ${res.deleted_count ?? 0} 条后续分支消息`)
    } catch (err) {
      toast.error(extractErrorMessage(err, '分支回溯失败'))
    } finally {
      setTruncating(false)
    }
  }

  const handleConfirmDeleteMessage = async () => {
    if (!sessionId || !deleteTargetId) return
    setDeleting(true)
    try {
      await deleteSessionMessage(sessionId, deleteTargetId)
      setDeleteTargetId(null)
      await invalidateSessionCaches()
      toast.success('消息已删除')
    } catch (err) {
      toast.error(extractErrorMessage(err, '删除消息失败'))
    } finally {
      setDeleting(false)
    }
  }

  if (!sessionId || !user) {
    return <SessionPickerLanding />
  }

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
  const activeModelCost = activeModel
    ? `${activeModel.cost_per_turn} ${activeModel.currency === 'moon' ? '月华' : '星元'}/轮`
    : undefined

  return (
    <div className="flex h-[calc(100dvh-7.5rem)] min-h-[520px] w-full min-w-0 overflow-hidden rounded-2xl border border-white/[0.08] bg-[#0b0b0f] md:h-[calc(100dvh-3rem)]">
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.08] bg-[#101015]/90 px-3.5 py-2.5 backdrop-blur-md">
          <div className="flex min-w-0 items-center gap-2.5">
            <Button
              variant="subtle"
              size="icon"
              aria-label="返回会话列表"
              onClick={() => {
                void stopActiveStream()
                navigate('/chat')
              }}
            >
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
                    onClick={() => {
                      setInspectorTab('tree')
                      setInspectorOpen(true)
                    }}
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
              onSelectVoice={(voiceId) => {
                setSelectedVoice(voiceId)
                void handlePersistAudioPreference({ tts_voice: voiceId })
              }}
              onToggleBgm={(enabled) => {
                setBgmEnabled(enabled)
                void handlePersistAudioPreference({ bgm_enabled: enabled })
              }}
            />

            <Button variant="ghost" size="sm" onClick={toggleInspectorOpen}>
              {inspectorOpen ? (
                <PanelRightClose className="h-4 w-4" aria-hidden="true" />
              ) : (
                <PanelRightOpen className="h-4 w-4" aria-hidden="true" />
              )}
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
            onForkFromMessage={(msgId) => {
              setForkTargetId(msgId)
              setForkName(`支线 ${(session.branches?.length ?? 1) + 1}`)
            }}
            onTruncateUntilMessage={(msgId) => setTruncateTargetId(msgId)}
            onDeleteMessage={(msgId) => setDeleteTargetId(msgId)}
            onSpeakMessage={(msg) => setSpeakingText(msg.content ?? '')}
            onInspectWorldbook={() => {
              setInspectorTab('worldbook')
              setInspectorOpen(true)
            }}
            onRetryLastPrompt={(prompt) => {
              void handleSendMessage(prompt)
            }}
          />
        </div>

        <div className="border-t border-white/[0.08] bg-[#0e0e13]/95 px-3 py-2.5 md:px-5">
          <div className="mx-auto w-full max-w-[855px]">
            <ChatComposerBar
              sessionId={session.id}
              activeModelName={activeModel?.display_name ?? '默认模型'}
              activeModelCost={activeModelCost}
              onSend={handleSendMessage}
              onOpenModelSelector={() => setModelSheetOpen(true)}
              onOpenInspector={() => {
                setInspectorTab('state')
                setInspectorOpen(true)
              }}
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
        onUpdateMountedIds={handleUpdateMountedWorldbooks}
        onSelectPreset={handleSelectPreset}
        onBranchChanged={() => {
          void invalidateSessionCaches()
        }}
      />

      <ModelSelectorSheet
        open={modelSheetOpen}
        onOpenChange={setModelSheetOpen}
        selectedModelId={session.model_id ?? activeModel?.id ?? null}
        onSelectModel={(model) => {
          void handleSelectModel(model)
        }}
      />

      <WorkbenchMessageDialogs
        forkTargetId={forkTargetId}
        forkName={forkName}
        forking={forking}
        onChangeForkName={setForkName}
        onCloseFork={() => setForkTargetId(null)}
        onConfirmFork={handleConfirmFork}
        truncateTargetId={truncateTargetId}
        truncating={truncating}
        onCloseTruncate={() => setTruncateTargetId(null)}
        onConfirmTruncate={handleConfirmTruncate}
        deleteTargetId={deleteTargetId}
        deleting={deleting}
        onCloseDelete={() => setDeleteTargetId(null)}
        onConfirmDelete={handleConfirmDeleteMessage}
      />
    </div>
  )
}
