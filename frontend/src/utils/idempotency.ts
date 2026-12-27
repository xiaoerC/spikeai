/**
 * 生成写操作幂等键（UUIDv4）。
 * 适用于每日签到、创作者打赏、会话推流等资金或状态变更接口的 `Idempotency-Key` 请求头。
 *
 * @example
 * const key = createIdempotencyKey('tip')
 */
export function createIdempotencyKey(prefix = 'req'): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}-${crypto.randomUUID()}`
  }
  const randomPart = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`
  return `${prefix}-${randomPart}`
}
