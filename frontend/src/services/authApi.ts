import { http } from '@/services/http'
import type { ApiSchema } from '@/types/api'

/** C 端账号密码登录（`POST /api/v1/auth/login`）。 */
export async function loginClient(
  payload: ApiSchema<'LoginRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AuthTokenData'>> {
  const response = await http.post<ApiSchema<'AuthTokenData'>>('/auth/login', payload, { signal })
  return response.data
}

/** C 端邮箱注册并可选绑定邀请码（`POST /api/v1/auth/register`）。 */
export async function registerClient(
  payload: ApiSchema<'RegisterRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AuthTokenData'>> {
  const response = await http.post<ApiSchema<'AuthTokenData'>>('/auth/register', payload, { signal })
  return response.data
}

/** 使用 Refresh Token 轮换获取新双令牌（`POST /api/v1/auth/refresh`）。 */
export async function refreshClientToken(
  payload: ApiSchema<'RefreshTokenRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AuthTokenData'>> {
  const response = await http.post<ApiSchema<'AuthTokenData'>>('/auth/refresh', payload, { signal })
  return response.data
}

/** 退出登录并吊销服务端当前会话令牌（`POST /api/v1/auth/logout`）。 */
export async function logoutClient(
  payload: ApiSchema<'LogoutRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'LogoutData'>> {
  const response = await http.post<ApiSchema<'LogoutData'>>('/auth/logout', payload, { signal })
  return response.data
}

/** 修改当前用户登录密码并递增 token_version 强制旧令牌失效（`POST /api/v1/auth/change-password`）。 */
export async function changeClientPassword(
  payload: ApiSchema<'ChangePasswordRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'LogoutData'>> {
  const response = await http.post<ApiSchema<'LogoutData'>>('/auth/change-password', payload, { signal })
  return response.data
}
