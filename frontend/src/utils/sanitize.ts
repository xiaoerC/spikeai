import DOMPurify from 'dompurify'

/** 轻量富文本净化允许的 HTML 标签白名单（严禁 script / iframe / style / object）。 */
export const SAFE_HTML_ALLOWED_TAGS: readonly string[] = [
  'section',
  'article',
  'header',
  'footer',
  'div',
  'p',
  'span',
  'br',
  'hr',
  'h1',
  'h2',
  'h3',
  'h4',
  'strong',
  'b',
  'em',
  'i',
  'u',
  's',
  'blockquote',
  'pre',
  'code',
  'ul',
  'ol',
  'li',
  'dl',
  'dt',
  'dd',
]

/** 轻量富文本净化允许的属性白名单（严禁 style 与任何 on* 事件属性）。 */
export const SAFE_HTML_ALLOWED_ATTRS: readonly string[] = ['class', 'title']

/**
 * 基于 DOMPurify 严格白名单净化不可信富文本 HTML 字符串。
 * 禁用 `style`、`aria-*`、`data-*`、事件处理器与 `javascript:` 协议，输出可直接安全渲染。
 *
 * @example
 * const safe = sanitizeRichHtml('<p>序言<script>evil()</script></p>')
 */
export function sanitizeRichHtml(rawHtml: string): string {
  if (!rawHtml.trim()) {
    return ''
  }
  return DOMPurify.sanitize(rawHtml, {
    ALLOWED_TAGS: [...SAFE_HTML_ALLOWED_TAGS],
    ALLOWED_ATTR: [...SAFE_HTML_ALLOWED_ATTRS],
    ALLOW_ARIA_ATTR: false,
    ALLOW_DATA_ATTR: false,
    FORBID_TAGS: ['script', 'style', 'iframe', 'object', 'embed', 'form', 'input'],
    FORBID_ATTR: ['style', 'onerror', 'onload', 'onclick', 'onmouseover'],
  })
}

/**
 * 将不可信 HTML 净化为可直接挂载到容器的 DocumentFragment，避免二次序列化引入 mXSS。
 */
export function sanitizeRichHtmlToFragment(rawHtml: string): DocumentFragment {
  if (!rawHtml.trim()) {
    return document.createDocumentFragment()
  }
  const fragment = DOMPurify.sanitize(rawHtml, {
    ALLOWED_TAGS: [...SAFE_HTML_ALLOWED_TAGS],
    ALLOWED_ATTR: [...SAFE_HTML_ALLOWED_ATTRS],
    ALLOW_ARIA_ATTR: false,
    ALLOW_DATA_ATTR: false,
    FORBID_TAGS: ['script', 'style', 'iframe', 'object', 'embed', 'form', 'input'],
    FORBID_ATTR: ['style', 'onerror', 'onload', 'onclick', 'onmouseover'],
    RETURN_DOM_FRAGMENT: true,
  })
  return fragment ?? document.createDocumentFragment()
}

/** 格式化紧凑统计数字（如 `1.2万` / `3.4k`），配合 `tabular-nums` 展示。 */
export function formatCompactNumber(value: number | null | undefined): string {
  const num = Number(value ?? 0)
  if (!Number.isFinite(num)) return '0'
  if (Math.abs(num) >= 100_000) {
    return `${(num / 10_000).toFixed(1)}万`
  }
  if (Math.abs(num) >= 10_000) {
    return `${(num / 10_000).toFixed(2)}万`
  }
  if (Math.abs(num) >= 1_000) {
    return `${(num / 1_000).toFixed(1)}k`
  }
  return String(Math.round(num))
}

/** 将 UTC ISO 时间字符串格式化为可读中文相对时间。 */
export function formatRelativeTime(isoDate: string | null | undefined): string {
  if (!isoDate) return '暂无记录'
  const ts = Date.parse(isoDate)
  if (!Number.isFinite(ts)) return isoDate
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000))
  if (diffSec < 60) return '刚刚'
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)} 分钟前`
  if (diffSec < 86_400) return `${Math.floor(diffSec / 3600)} 小时前`
  if (diffSec < 86_400 * 30) return `${Math.floor(diffSec / 86_400)} 天前`
  return formatDateTime(isoDate)
}

/** 将 UTC ISO 时间字符串格式化为本地年月日时分。 */
export function formatDateTime(isoDate: string | null | undefined): string {
  if (!isoDate) return '—'
  const date = new Date(isoDate)
  if (Number.isNaN(date.getTime())) return isoDate
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  const hh = String(date.getHours()).padStart(2, '0')
  const mm = String(date.getMinutes()).padStart(2, '0')
  return `${y}-${m}-${d} ${hh}:${mm}`
}
