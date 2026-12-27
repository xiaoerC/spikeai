import { useEffect, useRef } from 'react'
import { cn } from '@/utils/cn'
import { SAFE_HTML_ALLOWED_ATTRS, SAFE_HTML_ALLOWED_TAGS, sanitizeRichHtmlToFragment } from '@/utils/sanitize'

interface SanitizerSupportedElement extends HTMLElement {
  setHTML?: (
    input: string,
    options?: {
      sanitizer?: {
        elements?: string[]
        attributes?: string[]
      }
    },
  ) => void
}

export interface SafeHtmlProps {
  html: string
  className?: string
  emptyFallback?: string
}

/**
 * 轻量富文本安全渲染容器。
 * 优先使用浏览器原生 Sanitizer API (`Element.prototype.setHTML`)，缺失时回退至严格白名单
 * DOMPurify Fragment 挂载，彻底杜绝未净化 HTML 注入与 `style`/事件属性 XSS。
 */
export function SafeHtml({ html, className, emptyFallback = '' }: SafeHtmlProps) {
  const containerRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    const el = containerRef.current as SanitizerSupportedElement | null
    if (!el) return

    const source = html.trim()
    if (!source) {
      el.replaceChildren()
      return
    }

    if (typeof el.setHTML === 'function') {
      try {
        el.setHTML(source, {
          sanitizer: {
            elements: [...SAFE_HTML_ALLOWED_TAGS],
            attributes: [...SAFE_HTML_ALLOWED_ATTRS],
          },
        })
        return
      } catch {
        // 浏览器实验性签名差异时回退至确定性 DOMPurify Fragment 路径
      }
    }

    const fragment = sanitizeRichHtmlToFragment(source)
    el.replaceChildren(fragment)
  }, [html])

  if (!html.trim() && emptyFallback) {
    return <p className={cn('m-0 text-sm text-[var(--naro-text-muted)]', className)}>{emptyFallback}</p>
  }

  return (
    <div
      ref={containerRef}
      className={cn(
        'text-sm leading-relaxed text-[var(--naro-text-secondary)]',
        '[&_h1]:mb-2 [&_h1]:text-lg [&_h1]:font-semibold [&_h1]:text-[var(--naro-text)]',
        '[&_h2]:mb-2 [&_h2]:text-base [&_h2]:font-semibold [&_h2]:text-[var(--naro-text)]',
        '[&_h3]:mb-1.5 [&_h3]:text-sm [&_h3]:font-semibold [&_h3]:text-[var(--naro-text)]',
        '[&_p]:my-2 [&_blockquote]:my-3 [&_blockquote]:border-l-2 [&_blockquote]:border-amber-400/50 [&_blockquote]:pl-3 [&_blockquote]:italic [&_blockquote]:text-[var(--naro-text)]',
        '[&_ul]:my-2 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:my-2 [&_ol]:list-decimal [&_ol]:pl-5',
        '[&_strong]:font-semibold [&_strong]:text-[var(--naro-text)]',
        className,
      )}
    />
  )
}
