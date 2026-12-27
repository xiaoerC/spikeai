import { del, get, set } from 'idb-keyval'
import type { ApiSchema } from '@/types/api'

const SNAPSHOT_PREFIX = 'spikeai_chat_snap_v2:'
const MAX_SNAPSHOT_MESSAGES = 120

export interface SessionMessagesSnapshot {
  sessionId: string
  branchId: string
  updatedAt: number
  messages: ApiSchema<'ChatMessageData'>[]
}

function buildSnapshotKey(sessionId: string, branchId?: string | null): string {
  return `${SNAPSHOT_PREFIX}${sessionId}:${branchId || 'active'}`
}

/**
 * 将会话最近消息增量快照持久化至浏览器 IndexedDB，优化二次进入渲染速度。
 * 隐私模式或无 IndexedDB 环境安全降级，绝不阻断主对话。
 */
export async function saveSessionMessagesSnapshot(
  sessionId: string,
  branchId: string,
  messages: ApiSchema<'ChatMessageData'>[],
): Promise<void> {
  if (typeof indexedDB === 'undefined') return
  const payload: SessionMessagesSnapshot = {
    sessionId,
    branchId,
    updatedAt: Date.now(),
    messages: messages.slice(-MAX_SNAPSHOT_MESSAGES),
  }
  try {
    await set(buildSnapshotKey(sessionId, branchId), payload)
  } catch {
    // 浏览器配额不足或禁用存储时静默降级
  }
}

/** 读取指定会话分支的 IndexedDB 增量快照，缺失或异常时返回 `null`。 */
export async function loadSessionMessagesSnapshot(
  sessionId: string,
  branchId?: string | null,
): Promise<SessionMessagesSnapshot | null> {
  if (typeof indexedDB === 'undefined') return null
  try {
    const cached = await get<SessionMessagesSnapshot>(buildSnapshotKey(sessionId, branchId))
    if (!cached || !Array.isArray(cached.messages)) {
      return null
    }
    return cached
  } catch {
    return null
  }
}

/** 清理指定会话分支的本地快照缓存。 */
export async function clearSessionSnapshot(sessionId: string, branchId?: string | null): Promise<void> {
  if (typeof indexedDB === 'undefined') return
  try {
    await del(buildSnapshotKey(sessionId, branchId))
  } catch {
    // 忽略受限存储环境清理异常
  }
}
