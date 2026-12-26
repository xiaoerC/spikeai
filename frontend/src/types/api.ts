/**
 * C 端 OpenAPI 强类型契约统一重导出层。
 * 业务服务层与页面统一从 `@/types/api` 引用后端契约模型。
 *
 * @example
 * import type { ApiResponseEnvelope, ApiSchema } from '@/types/api'
 * type Health = ApiSchema<'HealthData'>
 */

export type { ApiResponseEnvelope, ApiSchema, components, operations, paths } from '@spikeai/api-types'
