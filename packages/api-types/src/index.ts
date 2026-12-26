/**
 * SpikeAI 前后端共享 OpenAPI 强类型契约导出入口。
 *
 * @example
 * import type { ApiResponseEnvelope, ApiSchema } from '@spikeai/api-types'
 * type HealthPayload = ApiSchema<'HealthData'>
 */

import type { components, operations, paths } from './openapi'

export type { components, operations, paths }

/** 按 OpenAPI Schema 名称提取后端响应或请求模型类型。 */
export type ApiSchema<K extends keyof components['schemas']> = components['schemas'][K]

/** SpikeAI 后端统一 JSON 响应包络（`code === 0` 表示成功）。 */
export interface ApiResponseEnvelope<T = unknown> {
  code: number
  message: string
  data: T
  request_id?: string | null
}
