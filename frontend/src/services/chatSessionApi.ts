import { http } from '@/services/http'
import type { ApiSchema, operations } from '@/types/api'

export type ChatSessionListQuery = NonNullable<
  operations['list_chat_sessions_api_v1_chat_sessions_get']['parameters']['query']
>

/** 查询当前用户近 7 日对话活跃柱状图、会话统计与最近一次续玩会话（`GET /api/v1/chat/sessions/activity`）。 */
export async function fetchChatSessionActivity(signal?: AbortSignal): Promise<ApiSchema<'ChatSessionActivityData'>> {
  const response = await http.get<ApiSchema<'ChatSessionActivityData'>>('/chat/sessions/activity', { signal })
  return response.data
}

/** 分页查询当前用户的历史对话会话列表（`GET /api/v1/chat/sessions`）。 */
export async function fetchChatSessions(
  params?: ChatSessionListQuery,
  signal?: AbortSignal,
): Promise<ApiSchema<'PaginatedData_ChatSessionSummaryData_'>> {
  const response = await http.get<ApiSchema<'PaginatedData_ChatSessionSummaryData_'>>('/chat/sessions', {
    params,
    signal,
  })
  return response.data
}

/** 获取指定会话的详情、分支与上下文配置（`GET /api/v1/chat/sessions/{session_id}`）。 */
export async function fetchChatSessionDetail(
  sessionId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'ChatSessionDetailData'>> {
  const response = await http.get<ApiSchema<'ChatSessionDetailData'>>(`/chat/sessions/${sessionId}`, { signal })
  return response.data
}

/** 创建新的角色对话会话（`POST /api/v1/chat/sessions`）。 */
export async function createChatSession(
  payload: ApiSchema<'CreateSessionRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'ChatSessionDetailData'>> {
  const response = await http.post<ApiSchema<'ChatSessionDetailData'>>('/chat/sessions', payload, { signal })
  return response.data
}

/** 更新会话标题、置顶、归档或绑定的模型与预设（`PATCH /api/v1/chat/sessions/{session_id}`）。 */
export async function updateChatSession(
  sessionId: string,
  payload: ApiSchema<'UpdateSessionRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'ChatSessionDetailData'>> {
  const response = await http.patch<ApiSchema<'ChatSessionDetailData'>>(`/chat/sessions/${sessionId}`, payload, {
    signal,
  })
  return response.data
}

/** 删除指定对话会话及关联分支消息（`DELETE /api/v1/chat/sessions/{session_id}`）。 */
export async function deleteChatSession(
  sessionId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'DeleteResultData'>> {
  const response = await http.delete<ApiSchema<'DeleteResultData'>>(`/chat/sessions/${sessionId}`, { signal })
  return response.data
}
