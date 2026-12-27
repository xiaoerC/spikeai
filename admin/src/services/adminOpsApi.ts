import { http, withIdempotencyHeader } from '@/services/http'
import type { ApiSchema } from '@/types/api'
import { createIdempotencyKey } from '@/utils/idempotency'

/** 获取实时 SQL 聚合运营大盘指标与近 7 日趋势（`GET /api/v1/admin/dashboard/overview`）。 */
export async function fetchDashboardOverview(signal?: AbortSignal): Promise<ApiSchema<'AdminDashboardOverviewOut'>> {
  const response = await http.get<ApiSchema<'AdminDashboardOverviewOut'>>('/admin/dashboard/overview', { signal })
  return response.data
}

/** 分页查询 C 端用户档案（`GET /api/v1/admin/c-users`）。 */
export async function fetchAdminCUsers(
  params?: { page?: number; page_size?: number; keyword?: string; status?: string },
  signal?: AbortSignal,
): Promise<ApiSchema<'PaginatedData_AdminCUserItemOut_'>> {
  const response = await http.get<ApiSchema<'PaginatedData_AdminCUserItemOut_'>>('/admin/c-users', { params, signal })
  return response.data
}

/** 获取单个 C 端用户完整档案（`GET /api/v1/admin/c-users/{user_id}`）。 */
export async function fetchAdminCUserDetail(
  userId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminCUserDetailOut'>> {
  const response = await http.get<ApiSchema<'AdminCUserDetailOut'>>(`/admin/c-users/${userId}`, { signal })
  return response.data
}

/** 更新 C 端用户启用/禁用状态并写入不可篡改审计日志（`PATCH /api/v1/admin/c-users/{user_id}/status`）。 */
export async function updateAdminCUserStatus(
  userId: string,
  payload: ApiSchema<'AdminCUserStatusUpdateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminCUserStatusOut'>> {
  const response = await http.patch<ApiSchema<'AdminCUserStatusOut'>>(`/admin/c-users/${userId}/status`, payload, {
    signal,
  })
  return response.data
}

/** 分页查询全站角色卡（`GET /api/v1/admin/characters`）。 */
export async function fetchAdminCharacters(
  params?: {
    page?: number
    page_size?: number
    keyword?: string
    status?: string
    category?: string
    is_nsfw?: boolean
    creator_id?: string
  },
  signal?: AbortSignal,
): Promise<ApiSchema<'PaginatedData_AdminCharacterItemOut_'>> {
  const response = await http.get<ApiSchema<'PaginatedData_AdminCharacterItemOut_'>>('/admin/characters', {
    params,
    signal,
  })
  return response.data
}

/** 获取角色卡审核详情（`GET /api/v1/admin/characters/{character_id}`）。 */
export async function fetchAdminCharacterDetail(
  characterId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminCharacterDetailOut'>> {
  const response = await http.get<ApiSchema<'AdminCharacterDetailOut'>>(`/admin/characters/${characterId}`, { signal })
  return response.data
}

/** 执行角色卡审核动作（`POST /api/v1/admin/characters/{character_id}/review`）。 */
export async function reviewAdminCharacter(
  characterId: string,
  payload: ApiSchema<'AdminCharacterReviewRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminCharacterReviewOut'>> {
  const response = await http.post<ApiSchema<'AdminCharacterReviewOut'>>(
    `/admin/characters/${characterId}/review`,
    payload,
    { signal },
  )
  return response.data
}

/** 分页查询全站对话会话列表（`GET /api/v1/admin/chats/sessions`）。 */
export async function fetchAdminChatSessions(
  params?: {
    page?: number
    page_size?: number
    keyword?: string
    user_id?: string
    character_id?: string
    is_archived?: boolean
  },
  signal?: AbortSignal,
): Promise<ApiSchema<'PaginatedData_AdminChatSessionItemOut_'>> {
  const response = await http.get<ApiSchema<'PaginatedData_AdminChatSessionItemOut_'>>('/admin/chats/sessions', {
    params,
    signal,
  })
  return response.data
}

/** 只读查看分支感知对话审计记录（`GET /api/v1/admin/chats/sessions/{session_id}/transcript`）。 */
export async function fetchAdminChatTranscript(
  sessionId: string,
  branchId?: string | null,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminChatTranscriptOut'>> {
  const response = await http.get<ApiSchema<'AdminChatTranscriptOut'>>(
    `/admin/chats/sessions/${sessionId}/transcript`,
    {
      params: branchId ? { branch_id: branchId } : undefined,
      signal,
    },
  )
  return response.data
}

/** 分页查询全站不可变资金流水账本（`GET /api/v1/admin/finance/transactions`）。 */
export async function fetchAdminFinanceTransactions(
  params?: {
    page?: number
    page_size?: number
    user_id?: string
    tx_type?: string
    currency?: 'star' | 'moon'
    idempotency_key?: string
  },
  signal?: AbortSignal,
): Promise<ApiSchema<'PaginatedData_AdminWalletTransactionOut_'>> {
  const response = await http.get<ApiSchema<'PaginatedData_AdminWalletTransactionOut_'>>(
    '/admin/finance/transactions',
    {
      params,
      signal,
    },
  )
  return response.data
}

/** 强幂等人工资金调账（`POST /api/v1/admin/finance/adjust`）。 */
export async function adjustAdminWallet(
  payload: ApiSchema<'AdminFinanceAdjustRequest'>,
  idempotencyKey?: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminFinanceMutationOut'>> {
  const key = idempotencyKey ?? createIdempotencyKey('adjust')
  const response = await http.post<ApiSchema<'AdminFinanceMutationOut'>>('/admin/finance/adjust', payload, {
    headers: withIdempotencyHeader(key),
    signal,
  })
  return response.data
}

/** 单次防重放资金单据反向冲正（`POST /api/v1/admin/finance/refund`）。 */
export async function refundAdminTransaction(
  payload: ApiSchema<'AdminFinanceRefundRequest'>,
  idempotencyKey?: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminFinanceMutationOut'>> {
  const key = idempotencyKey ?? createIdempotencyKey('refund')
  const response = await http.post<ApiSchema<'AdminFinanceMutationOut'>>('/admin/finance/refund', payload, {
    headers: withIdempotencyHeader(key),
    signal,
  })
  return response.data
}

/** 只读多维分页检索不可篡改审计日志（`GET /api/v1/admin/audit/logs`）。 */
export async function fetchAdminAuditLogs(
  params?: {
    page?: number
    page_size?: number
    actor_type?: 'client' | 'admin' | 'system'
    actor_name?: string
    action?: string
    resource_type?: string
    status?: 'success' | 'denied' | 'failed'
    request_id?: string
  },
  signal?: AbortSignal,
): Promise<ApiSchema<'PaginatedData_AuditLogOut_'>> {
  const response = await http.get<ApiSchema<'PaginatedData_AuditLogOut_'>>('/admin/audit/logs', { params, signal })
  return response.data
}
