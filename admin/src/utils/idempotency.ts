/**
 * 生成后台写操作幂等键（UUIDv4），用于资金调账与单据反向冲正 `Idempotency-Key` 请求头。
 */
export function createIdempotencyKey(prefix = 'adm'): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}-${crypto.randomUUID()}`
  }
  const randomPart = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`
  return `${prefix}-${randomPart}`
}
