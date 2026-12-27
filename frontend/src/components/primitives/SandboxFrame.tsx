import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { cn } from '@/utils/cn'

const SANDBOX_MIN_HEIGHT = 80
const SANDBOX_MAX_HEIGHT = 960
const SANDBOX_RESIZE_TYPE = 'naro-sandbox-resize'

export interface SandboxFrameProps {
  html: string
  title?: string
  minHeight?: number
  maxHeight?: number
  className?: string
}

function buildSandboxedSrcDoc(rawHtml: string, frameToken: string): string {
  const safeToken = JSON.stringify(frameToken)
  const resizeScript = `
    (function () {
      var token = ${safeToken};
      function reportHeight() {
        var h = Math.max(
          document.body ? document.body.scrollHeight : 0,
          document.documentElement ? document.documentElement.scrollHeight : 0
        );
        window.parent.postMessage({ type: '${SANDBOX_RESIZE_TYPE}', token: token, height: h }, '*');
      }
      window.addEventListener('load', reportHeight);
      if (typeof ResizeObserver !== 'undefined' && document.body) {
        new ResizeObserver(reportHeight).observe(document.body);
      }
      setTimeout(reportHeight, 60);
    })();
  `

  return [
    '<!doctype html>',
    '<html lang="zh-CN">',
    '<head>',
    '<meta charset="utf-8" />',
    '<meta name="viewport" content="width=device-width,initial-scale=1" />',
    "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; font-src data:;\" />",
    '<style>',
    'html,body{margin:0;padding:8px 10px;background:#121216;color:#e4e4e7;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC",sans-serif;font-size:13px;line-height:1.55;overflow-x:hidden;}',
    '*{box-sizing:border-box;max-width:100%;}',
    '</style>',
    '</head>',
    `<body>${rawHtml}<script>${resizeScript}</script></body>`,
    '</html>',
  ].join('')
}

/**
 * 角色卡自定义 HTML/CSS 状态面板强隔离沙箱容器。
 *
 * 安全不变量：
 * - `<iframe sandbox="allow-scripts">` 严禁附加 `allow-same-origin`，阻断读取主站 Cookie / Storage / DOM；
 * - 注入 `default-src 'none'` 严格 CSP，禁止任何外联请求与表单提交；
 * - 仅接受经 `event.source === iframeRef.current?.contentWindow` 与实例 `token` 双重校验的高度同步消息。
 */
export function SandboxFrame({
  html,
  title = '受控隔离状态面板',
  minHeight = SANDBOX_MIN_HEIGHT,
  maxHeight = SANDBOX_MAX_HEIGHT,
  className,
}: SandboxFrameProps) {
  const iframeRef = useRef<HTMLIFrameElement | null>(null)
  const frameToken = useId()
  const [frameHeight, setFrameHeight] = useState<number>(Math.max(SANDBOX_MIN_HEIGHT, minHeight))

  const srcDoc = useMemo(() => buildSandboxedSrcDoc(html, frameToken), [html, frameToken])

  useEffect(() => {
    const handleMessage = (event: MessageEvent<unknown>) => {
      if (!iframeRef.current || event.source !== iframeRef.current.contentWindow) {
        return
      }
      if (typeof event.data !== 'object' || event.data === null) {
        return
      }
      const payload = event.data as Record<string, unknown>
      if (payload.type !== SANDBOX_RESIZE_TYPE || payload.token !== frameToken) {
        return
      }
      const rawHeight = Number(payload.height)
      if (!Number.isFinite(rawHeight)) {
        return
      }
      const clamped = Math.min(maxHeight, Math.max(minHeight, Math.ceil(rawHeight)))
      setFrameHeight(clamped)
    }

    window.addEventListener('message', handleMessage)
    return () => {
      window.removeEventListener('message', handleMessage)
    }
  }, [frameToken, maxHeight, minHeight])

  return (
    <div className={cn('overflow-hidden rounded-xl border border-white/[0.1] bg-[#121216]', className)}>
      <iframe
        ref={iframeRef}
        title={title}
        sandbox="allow-scripts"
        referrerPolicy="no-referrer"
        srcDoc={srcDoc}
        height={frameHeight}
        className="block w-full border-0 bg-[#121216]"
      />
    </div>
  )
}
