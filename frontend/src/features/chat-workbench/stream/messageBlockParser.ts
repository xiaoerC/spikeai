export type MessageBlockSegment =
  | { kind: 'sandbox-card'; html: string; label: string }
  | { kind: 'code'; language: string; code: string }
  | { kind: 'rich-html'; html: string }
  | { kind: 'text'; text: string }

const HTML_CARD_FENCE_RE = /```html-card[ \t]*\r?\n([\s\S]*?)```/i
const CODE_FENCE_RE = /```([a-zA-Z0-9_+-]*)[ \t]*\r?\n([\s\S]*?)```/
const MVU_CARD_OPEN_RE = /<div\b[^>]*\bclass\s*=\s*["'][^"']*\bmvu-card\b[^"']*["'][^>]*>/i
const RICH_HTML_TAG_RE =
  /<(?:p|div|span|section|article|blockquote|ul|ol|li|h[1-4]|strong|em|b|i|br|hr|dl|dt|dd)\b[^>]*>/i

/** 从不可信 JSON 追踪载荷中提取非空字符串 ID 列表。 */
export function readTraceIdList(value: unknown): string[] {
  if (!Array.isArray(value)) return []
  return value.filter((item): item is string => typeof item === 'string' && item.trim() !== '')
}

function findBalancedDivEnd(source: string, openIndex: number): number {
  const scanner = /<(\/?)div\b[^>]*>/gi
  scanner.lastIndex = openIndex
  let depth = 0
  let match = scanner.exec(source)
  while (match !== null) {
    depth += match[1] === '/' ? -1 : 1
    if (depth === 0) return match.index + match[0].length
    match = scanner.exec(source)
  }
  return source.length
}

function pushTextOrRich(segments: MessageBlockSegment[], rawChunk: string): void {
  const trimmed = rawChunk.trim()
  if (!trimmed) return
  segments.push(RICH_HTML_TAG_RE.test(trimmed) ? { kind: 'rich-html', html: trimmed } : { kind: 'text', text: trimmed })
}

/**
 * 将单条消息内容解析为有序安全渲染段：
 * 识别 `html-card` 围栏与 `<div class="mvu-card">` 状态卡片送入沙箱，其余拆分为代码块、轻量富文本或纯正文。
 */
export function parseMessageBlocks(content: string): MessageBlockSegment[] {
  if (!content.trim()) return []
  const segments: MessageBlockSegment[] = []
  let cursor = 0

  while (cursor < content.length) {
    const rest = content.slice(cursor)
    const htmlCard = HTML_CARD_FENCE_RE.exec(rest)
    const mvuCard = MVU_CARD_OPEN_RE.exec(rest)
    const codeFence = CODE_FENCE_RE.exec(rest)

    const hits: Array<{ type: 'html-card' | 'mvu-card' | 'code'; index: number }> = []
    if (htmlCard) hits.push({ type: 'html-card', index: htmlCard.index })
    if (mvuCard) hits.push({ type: 'mvu-card', index: mvuCard.index })
    if (codeFence && (codeFence[1] ?? '').toLowerCase() !== 'html-card') {
      hits.push({ type: 'code', index: codeFence.index })
    }

    if (hits.length === 0) {
      pushTextOrRich(segments, rest)
      break
    }

    hits.sort((a, b) => a.index - b.index)
    const first = hits[0]
    if (!first) break
    if (first.index > 0) pushTextOrRich(segments, rest.slice(0, first.index))

    if (first.type === 'html-card' && htmlCard) {
      const cardHtml = (htmlCard[1] ?? '').trim()
      if (cardHtml) segments.push({ kind: 'sandbox-card', html: cardHtml, label: '自定义状态卡片' })
      cursor += htmlCard.index + htmlCard[0].length
    } else if (first.type === 'mvu-card' && mvuCard) {
      const absStart = cursor + mvuCard.index
      const absEnd = findBalancedDivEnd(content, absStart)
      const cardHtml = content.slice(absStart, absEnd).trim()
      if (cardHtml) segments.push({ kind: 'sandbox-card', html: cardHtml, label: 'MVU 状态面板' })
      cursor = absEnd
    } else if (first.type === 'code' && codeFence) {
      segments.push({
        kind: 'code',
        language: (codeFence[1] ?? '').trim() || 'text',
        code: (codeFence[2] ?? '').replace(/\n$/, ''),
      })
      cursor += codeFence.index + codeFence[0].length
    } else {
      break
    }
  }

  return segments
}
