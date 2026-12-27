import { http, withIdempotencyHeader } from '@/services/http'
import type { ApiSchema, operations } from '@/types/api'
import { createIdempotencyKey } from '@/utils/idempotency'

export type WalletTransactionsQuery = NonNullable<
  operations['list_wallet_transactions_api_v1_wallet_transactions_get']['parameters']['query']
>

/** 获取当前用户资料、双币余额与成长等级（`GET /api/v1/users/me`）。 */
export async function fetchMyProfile(signal?: AbortSignal): Promise<ApiSchema<'UserProfileData'>> {
  const response = await http.get<ApiSchema<'UserProfileData'>>('/users/me', { signal })
  return response.data
}

/** 更新当前用户昵称、头像或个人简介（`PUT /api/v1/users/me`）。 */
export async function updateMyProfile(
  payload: ApiSchema<'UpdateProfileRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'UserProfileData'>> {
  const response = await http.put<ApiSchema<'UserProfileData'>>('/users/me', payload, { signal })
  return response.data
}

/** 获取专属邀请码、已邀请人数与累计星元奖励（`GET /api/v1/users/me/invites`）。 */
export async function fetchMyInvites(signal?: AbortSignal): Promise<ApiSchema<'InviteSummaryData'>> {
  const response = await http.get<ApiSchema<'InviteSummaryData'>>('/users/me/invites', { signal })
  return response.data
}

/** 查询 CSO 双币钱包实时余额与连续签到天数（`GET /api/v1/wallet/balance`）。 */
export async function fetchWalletBalance(signal?: AbortSignal): Promise<ApiSchema<'WalletBalanceData'>> {
  const response = await http.get<ApiSchema<'WalletBalanceData'>>('/wallet/balance', { signal })
  return response.data
}

/** 分页查询只追加不可变资金流水账本（`GET /api/v1/wallet/transactions`）。 */
export async function fetchWalletTransactions(
  params?: WalletTransactionsQuery,
  signal?: AbortSignal,
): Promise<ApiSchema<'PaginatedData_WalletTransactionData_'>> {
  const response = await http.get<ApiSchema<'PaginatedData_WalletTransactionData_'>>('/wallet/transactions', {
    params,
    signal,
  })
  return response.data
}

/** 领取每日签到星元奖励（自动携带 `Idempotency-Key` 防并发重入）。 */
export async function claimDailyCheckin(
  idempotencyKey?: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'DailyCheckinData'>> {
  const key = idempotencyKey ?? createIdempotencyKey('checkin')
  const response = await http.post<ApiSchema<'DailyCheckinData'>>('/wallet/checkin', undefined, {
    headers: withIdempotencyHeader(key),
    signal,
  })
  return response.data
}
