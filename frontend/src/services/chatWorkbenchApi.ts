import { http } from '@/services/http'
import type { ApiSchema } from '@/types/api'

/** 获取当前分支有序消息祖先链（`GET /api/v1/chat/sessions/{session_id}/messages`）。 */
export async function fetchSessionMessages(
  sessionId: string,
  branchId?: string | null,
  signal?: AbortSignal,
): Promise<ApiSchema<'ChatMessageListData'>> {
  const response = await http.get<ApiSchema<'ChatMessageListData'>>(`/chat/sessions/${sessionId}/messages`, {
    params: branchId ? { branch_id: branchId } : undefined,
    signal,
  })
  return response.data
}

/** 软删除会话内单条消息（`DELETE /api/v1/chat/sessions/{session_id}/messages/{message_id}`）。 */
export async function deleteSessionMessage(
  sessionId: string,
  messageId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'DeleteResultData'>> {
  const response = await http.delete<ApiSchema<'DeleteResultData'>>(
    `/chat/sessions/${sessionId}/messages/${messageId}`,
    { signal },
  )
  return response.data
}

/** 获取完整剧情 DAG 分支树拓扑与全部分支列表（`GET /api/v1/chat/sessions/{session_id}/tree`）。 */
export async function fetchSessionTree(sessionId: string, signal?: AbortSignal): Promise<ApiSchema<'StoryDagData'>> {
  const response = await http.get<ApiSchema<'StoryDagData'>>(`/chat/sessions/${sessionId}/tree`, { signal })
  return response.data
}

/** 从指定消息节点创建新剧情分叉分支（`POST /api/v1/chat/sessions/{session_id}/branches/fork`）。 */
export async function forkSessionBranch(
  sessionId: string,
  payload: ApiSchema<'ForkBranchRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'StoryBranchData'>> {
  const response = await http.post<ApiSchema<'StoryBranchData'>>(`/chat/sessions/${sessionId}/branches/fork`, payload, {
    signal,
  })
  return response.data
}

/** 切换会话当前激活剧情分支（`POST /api/v1/chat/sessions/{session_id}/branches/{branch_id}/switch`）。 */
export async function switchSessionBranch(
  sessionId: string,
  branchId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'StoryBranchData'>> {
  const response = await http.post<ApiSchema<'StoryBranchData'>>(
    `/chat/sessions/${sessionId}/branches/${branchId}/switch`,
    undefined,
    { signal },
  )
  return response.data
}

/** 回溯截断当前分支至指定节点，保留跨分支共享祖先（`POST /api/v1/chat/sessions/{session_id}/branches/{branch_id}/truncate`）。 */
export async function truncateSessionBranch(
  sessionId: string,
  branchId: string,
  payload: ApiSchema<'TruncateBranchRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'TruncateBranchData'>> {
  const response = await http.post<ApiSchema<'TruncateBranchData'>>(
    `/chat/sessions/${sessionId}/branches/${branchId}/truncate`,
    payload,
    { signal },
  )
  return response.data
}

/** 重命名或归档分支（`PATCH /api/v1/chat/sessions/{session_id}/branches/{branch_id}`）。 */
export async function updateSessionBranch(
  sessionId: string,
  branchId: string,
  payload: ApiSchema<'UpdateBranchRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'StoryBranchData'>> {
  const response = await http.patch<ApiSchema<'StoryBranchData'>>(
    `/chat/sessions/${sessionId}/branches/${branchId}`,
    payload,
    { signal },
  )
  return response.data
}

/** 获取 38 变量主控台、玩家人设与长期记忆块（`GET /api/v1/chat/sessions/{session_id}/control-panel`）。 */
export async function fetchControlPanel(
  sessionId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'ControlPanelData'>> {
  const response = await http.get<ApiSchema<'ControlPanelData'>>(`/chat/sessions/${sessionId}/control-panel`, {
    signal,
  })
  return response.data
}

/** 更新 38 变量主控台与长期记忆块（`PUT /api/v1/chat/sessions/{session_id}/control-panel`）。 */
export async function updateControlPanel(
  sessionId: string,
  payload: ApiSchema<'ControlPanelUpdateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'ControlPanelData'>> {
  const response = await http.put<ApiSchema<'ControlPanelData'>>(`/chat/sessions/${sessionId}/control-panel`, payload, {
    signal,
  })
  return response.data
}

/** 获取 6-Tab 纯语义叙事状态机（`GET /api/v1/chat/sessions/{session_id}/narrative-state`）。 */
export async function fetchNarrativeState(
  sessionId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'NarrativeStateData'>> {
  const response = await http.get<ApiSchema<'NarrativeStateData'>>(`/chat/sessions/${sessionId}/narrative-state`, {
    signal,
  })
  return response.data
}

/** 手动更新 6-Tab 叙事状态机（`PUT /api/v1/chat/sessions/{session_id}/narrative-state`）。 */
export async function updateNarrativeState(
  sessionId: string,
  payload: ApiSchema<'NarrativeStateUpdateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'NarrativeStateData'>> {
  const response = await http.put<ApiSchema<'NarrativeStateData'>>(
    `/chat/sessions/${sessionId}/narrative-state`,
    payload,
    { signal },
  )
  return response.data
}

/** 优雅中止正在推流的 SSE 对话（`POST /api/v1/chat/streams/{stream_id}/stop`）。 */
export async function stopChatStream(streamId: string): Promise<ApiSchema<'StopStreamData'>> {
  const response = await http.post<ApiSchema<'StopStreamData'>>(`/chat/streams/${streamId}/stop`)
  return response.data
}

/** 查询 C 端公开可用模型目录与实时性能指标（TTFT/成功率/负载）。 */
export async function fetchPublicLLMModels(signal?: AbortSignal): Promise<ApiSchema<'PublicLLMModelListData'>> {
  const response = await http.get<ApiSchema<'PublicLLMModelListData'>>('/llm/models', { signal })
  return response.data
}

/** 查询白名单 TTS 音色列表（`GET /api/v1/tts/voices`）。 */
export async function fetchTTSVoices(signal?: AbortSignal): Promise<ApiSchema<'TTSVoiceListData'>> {
  const response = await http.get<ApiSchema<'TTSVoiceListData'>>('/tts/voices', { signal })
  return response.data
}

/** 合成受控限流 TTS MP3 语音字节流（`POST /api/v1/tts/synthesize`）。 */
export async function synthesizeTTSAudio(
  payload: ApiSchema<'TTSSynthesizeRequest'>,
  signal?: AbortSignal,
): Promise<Blob> {
  const response = await http.post<Blob>('/tts/synthesize', payload, {
    responseType: 'blob',
    signal,
  })
  return response.data
}
