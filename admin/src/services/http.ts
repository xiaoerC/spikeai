import axios, { type AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from 'axios'
import type { ApiResponseEnvelope, ApiSchema } from '@/types/api'

const CSRF_HEADER_NAME = 'X-SpikeAI-Requested-With'
const CSRF_HEADER_VALUE = 'fetch'
const ADMIN_REFRESH_SUFFIX = '/admin/auth/refresh'

const STATUS_FALLBACK_MESSAGES: Record<number, string> = {
  401: '管理员会话已失效，请重新登录',
  403: '当前管理员角色无权执行此操作',
  404: '请求的后台资源不存在',
  409: '资源状态冲突或幂等键已存在',
  422: '请求参数校验未通过',
  429: '管理接口请求过于频繁，请稍后再试',
  502: '后端网关服务异常，请稍后重试',
  503: '后端服务暂不可用，请检查依赖状态',
}

/** 管理后台统一业务异常（响应包络 `code !== 0` 时抛出）。 */
export class ApiBusinessError extends Error {
  readonly code: number
  readonly requestId: string | null
  readonly status: number | undefined

  constructor(code: number, message: string, requestId?: string | null, status?: number) {
    super(message)
    this.name = 'ApiBusinessError'
    this.code = code
    this.requestId = requestId ?? null
    this.status = status
  }
}

interface RetryableAdminRequestConfig extends InternalAxiosRequestConfig {
  _retriedAfterRefresh?: boolean
}

let inMemoryAccessToken: string | null = null
let unauthorizedHandler: (() => void) | null = null
let tokenRefreshHandler: (() => Promise<string | null>) | null = null
let inflightRefreshPromise: Promise<string | null> | null = null

/** 读取当前内存态管理员 Bearer 令牌。 */
export function getAccessToken(): string | null {
  return inMemoryAccessToken
}

/** 写入内存态管理员 Bearer 令牌。 */
export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token
}

/** 清空内存态管理员 Bearer 令牌。 */
export function clearAccessToken(): void {
  inMemoryAccessToken = null
}

/** 注册管理台 401 鉴权失效处理器。 */
export function setUnauthorizedHandler(handler: () => void): void {
  unauthorizedHandler = handler
}

/** 注册管理台 401 单飞刷新回调。 */
export function setTokenRefreshHandler(handler: (() => Promise<string | null>) | null): void {
  tokenRefreshHandler = handler
}

/** 构造携带 `Idempotency-Key` 请求头。 */
export function withIdempotencyHeader(idempotencyKey: string): Record<string, string> {
  return { 'Idempotency-Key': idempotencyKey }
}

function isApiResponseEnvelope(payload: unknown): payload is ApiResponseEnvelope<unknown> {
  if (typeof payload !== 'object' || payload === null) {
    return false
  }
  const candidate = payload as Record<string, unknown>
  return typeof candidate.code === 'number' && typeof candidate.message === 'string' && 'data' in candidate
}

/** 提取用户可读的错误提示文案。 */
export function extractErrorMessage(error: unknown, fallback = '请求失败，请稍后重试'): string {
  if (error instanceof ApiBusinessError) {
    return error.message || fallback
  }
  if (axios.isAxiosError(error)) {
    const payload = error.response?.data
    if (isApiResponseEnvelope(payload) && payload.message) {
      return payload.message
    }
    if (typeof payload === 'object' && payload !== null && 'detail' in payload) {
      const detail = (payload as { detail?: unknown }).detail
      if (typeof detail === 'string' && detail.trim()) {
        return detail
      }
    }
    const status = error.response?.status
    if (status !== undefined && STATUS_FALLBACK_MESSAGES[status]) {
      return STATUS_FALLBACK_MESSAGES[status]
    }
    if (error.code === 'ERR_NETWORK') {
      return '无法连接后端 API 服务，请检查 8080 端口连通性'
    }
    return fallback
  }
  if (error instanceof Error && error.message) {
    return error.message
  }
  return fallback
}

/** 管理后台统一 Axios 实例（自动注入 Admin Bearer、解包 `ApiResponseEnvelope` 并支持 401 单飞刷新）。 */
export const http = axios.create({
  baseURL: '/api/v1',
  timeout: 30_000,
  withCredentials: true,
  headers: {
    [CSRF_HEADER_NAME]: CSRF_HEADER_VALUE,
  },
})

http.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = getAccessToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  if (!config.headers[CSRF_HEADER_NAME]) {
    config.headers[CSRF_HEADER_NAME] = CSRF_HEADER_VALUE
  }
  return config
})

async function runSingleFlightRefresh(): Promise<string | null> {
  if (!tokenRefreshHandler) return null
  if (!inflightRefreshPromise) {
    inflightRefreshPromise = tokenRefreshHandler().finally(() => {
      inflightRefreshPromise = null
    })
  }
  return inflightRefreshPromise
}

http.interceptors.response.use(
  (response: AxiosResponse) => {
    const payload: unknown = response.data
    if (isApiResponseEnvelope(payload)) {
      if (payload.code !== 0) {
        return Promise.reject(
          new ApiBusinessError(
            payload.code,
            payload.message || '后台业务请求失败',
            payload.request_id,
            response.status,
          ),
        )
      }
      return {
        ...response,
        data: payload.data,
      }
    }
    return response
  },
  async (error: AxiosError) => {
    const originalConfig = error.config as RetryableAdminRequestConfig | undefined
    const isUnauthorized = error.response?.status === 401
    const isRefreshReq = Boolean(originalConfig?.url?.includes(ADMIN_REFRESH_SUFFIX))

    if (isUnauthorized && originalConfig && !originalConfig._retriedAfterRefresh && !isRefreshReq) {
      originalConfig._retriedAfterRefresh = true
      const nextToken = await runSingleFlightRefresh()
      if (nextToken) {
        originalConfig.headers.Authorization = `Bearer ${nextToken}`
        return http.request(originalConfig)
      }
    }

    if (isUnauthorized) {
      clearAccessToken()
      unauthorizedHandler?.()
    }
    return Promise.reject(error)
  },
)

/** 探测后端存活状态（`GET /api/v1/health`）。 */
export async function fetchHealth(signal?: AbortSignal): Promise<ApiSchema<'HealthData'>> {
  const response = await http.get<ApiSchema<'HealthData'>>('/health', { signal })
  return response.data
}

/** 探测后端就绪及基础设施依赖状态（`GET /api/v1/ready`）。 */
export async function fetchReady(signal?: AbortSignal): Promise<ApiSchema<'ReadyData'>> {
  const response = await http.get<ApiSchema<'ReadyData'>>('/ready', { signal })
  return response.data
}
