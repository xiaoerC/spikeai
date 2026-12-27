import { http } from '@/services/http'
import type { ApiSchema } from '@/types/api'

/** 后台管理员账号密码登录（`POST /api/v1/admin/auth/login`）。 */
export async function loginAdmin(
  payload: ApiSchema<'AdminLoginRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminLoginResponse'>> {
  const response = await http.post<ApiSchema<'AdminLoginResponse'>>('/admin/auth/login', payload, { signal })
  return response.data
}

/** 后台 Refresh Token 轮换（`POST /api/v1/admin/auth/refresh`）。 */
export async function refreshAdminTokens(
  payload: ApiSchema<'AdminRefreshRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminTokenPair'>> {
  const response = await http.post<ApiSchema<'AdminTokenPair'>>('/admin/auth/refresh', payload, { signal })
  return response.data
}

/** 后台退出登录并吊销当前令牌（`POST /api/v1/admin/auth/logout`）。 */
export async function logoutAdmin(
  payload: ApiSchema<'AdminLogoutRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminActionAck'>> {
  const response = await http.post<ApiSchema<'AdminActionAck'>>('/admin/auth/logout', payload, { signal })
  return response.data
}

/** 拉取当前管理员资料、有效权限码与动态菜单树（`GET /api/v1/admin/auth/me`）。 */
export async function fetchAdminMe(signal?: AbortSignal): Promise<ApiSchema<'AdminMeResponse'>> {
  const response = await http.get<ApiSchema<'AdminMeResponse'>>('/admin/auth/me', { signal })
  return response.data
}

/** 管理员修改自身登录密码（`POST /api/v1/admin/auth/change-password`）。 */
export async function changeAdminPassword(
  payload: ApiSchema<'AdminChangePasswordRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminActionAck'>> {
  const response = await http.post<ApiSchema<'AdminActionAck'>>('/admin/auth/change-password', payload, { signal })
  return response.data
}
