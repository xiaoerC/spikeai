import { observeElementRect, useVirtualizer, type Virtualizer } from '@tanstack/react-virtual'
import { ArrowDown, MessageSquareText } from 'lucide-react'
import { type ReactNode, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Button } from '@/components/primitives/Button'
import { EmptyState, Skeleton } from '@/components/primitives/Card'
import { MessageBlockRegistry } from '@/features/chat-workbench/stream/MessageBlockRegistry'
import { StreamingBubble } from '@/features/chat-workbench/stream/StreamingBubble'
import { useChatRuntimeStore } from '@/stores/chatRuntimeStore'
import { type ReaderFontScale, useUiStore } from '@/stores/uiStore'
import type { ApiSchema } from '@/types/api'
import { cn } from '@/utils/cn'

const ESTIMATED_MESSAGE_HEIGHT = 184
const VIRTUAL_OVERSCAN = 6
const AUTO_FOLLOW_BOTTOM_THRESHOLD = 96
const FALLBACK_VIEWPORT_RECT = { width: 855, height: 640 }

const READER_FONT_SCALE_CLASSES: Record<ReaderFontScale, string> = {
  compact:
    'text-[13px] leading-6 [&_article_p:not(.text-xs)]:text-[13px] [&_article_p:not(.text-xs)]:leading-6 [&_article_blockquote]:text-[13px] [&_article_blockquote]:leading-6 [&_section_p.whitespace-pre-wrap:not(.text-xs)]:text-[13px] [&_section_p.whitespace-pre-wrap:not(.text-xs)]:leading-6',
  standard:
    'text-sm leading-7 [&_article_p:not(.text-xs)]:text-sm [&_article_p:not(.text-xs)]:leading-7 [&_article_blockquote]:text-sm [&_article_blockquote]:leading-7 [&_section_p.whitespace-pre-wrap:not(.text-xs)]:text-sm [&_section_p.whitespace-pre-wrap:not(.text-xs)]:leading-7',
  comfortable:
    'text-[15px] leading-8 [&_article_p:not(.text-xs)]:text-[15px] [&_article_p:not(.text-xs)]:leading-8 [&_article_blockquote]:text-[15px] [&_article_blockquote]:leading-8 [&_section_p.whitespace-pre-wrap:not(.text-xs)]:text-[15px] [&_section_p.whitespace-pre-wrap:not(.text-xs)]:leading-8',
}

type ElementRectObserverCallback = Parameters<typeof observeElementRect>[1]

function observeViewportRect(instance: Virtualizer<HTMLDivElement, Element>, cb: ElementRectObserverCallback) {
  return observeElementRect(instance, (rect) => {
    if (rect.height <= 0) {
      cb(FALLBACK_VIEWPORT_RECT)
      return
    }
    cb(rect)
  })
}

interface VirtualTrackProps {
  totalHeight: number
  children: ReactNode
}

function VirtualTrack({ totalHeight, children }: VirtualTrackProps) {
  const trackRef = useRef<HTMLDivElement | null>(null)

  useLayoutEffect(() => {
    if (trackRef.current) {
      trackRef.current.style.height = `${Math.max(0, Math.ceil(totalHeight))}px`
    }
  }, [totalHeight])

  return (
    <div ref={trackRef} className="relative w-full">
      {children}
    </div>
  )
}

interface VirtualRowBoxProps {
  index: number
  offsetY: number
  measureElement: (node: HTMLElement | null) => void
  children: ReactNode
}

function VirtualRowBox({ index, offsetY, measureElement, children }: VirtualRowBoxProps) {
  const rowRef = useRef<HTMLDivElement | null>(null)

  const setCombinedRef = useCallback(
    (node: HTMLDivElement | null) => {
      rowRef.current = node
      measureElement(node)
    },
    [measureElement],
  )

  useLayoutEffect(() => {
    if (rowRef.current) {
      rowRef.current.style.transform = `translateY(${Math.round(offsetY)}px)`
    }
  }, [offsetY])

  return (
    <div ref={setCombinedRef} data-index={index} className="absolute top-0 left-0 w-full">
      {children}
    </div>
  )
}

export interface ChatStreamCanvasProps {
  sessionId: string
  characterName: string
  characterAvatarUrl?: string
  userName?: string
  messages: ApiSchema<'ChatMessageData'>[]
  isLoading?: boolean
  onForkFromMessage: (messageId: string) => void
  onTruncateUntilMessage: (messageId: string) => void
  onDeleteMessage: (messageId: string) => void
  onSpeakMessage: (message: ApiSchema<'ChatMessageData'>) => void
  onInspectWorldbook?: () => void
  onRetryLastPrompt?: (prompt: string) => void
}

/**
 * 动态高度虚拟化叙事阅读画布（居中 `max-w-[855px]`）：
 * 通过 `@tanstack/react-virtual` 承载长对话消息流，底部平滑自动跟随并隔离流式高频增量气泡。
 */
export function ChatStreamCanvas({
  sessionId,
  characterName,
  characterAvatarUrl,
  userName = '你',
  messages,
  isLoading = false,
  onForkFromMessage,
  onTruncateUntilMessage,
  onDeleteMessage,
  onSpeakMessage,
  onInspectWorldbook,
  onRetryLastPrompt,
}: ChatStreamCanvasProps) {
  const scrollContainerRef = useRef<HTMLDivElement | null>(null)
  const streamingTailRef = useRef<HTMLDivElement | null>(null)
  const isFollowingBottomRef = useRef(true)
  const [showScrollToBottom, setShowScrollToBottom] = useState(false)

  const isSessionStreaming = useChatRuntimeStore((state) => state.isStreaming && state.activeSessionId === sessionId)
  const readerFontScale = useUiStore((s) => s.preferences.readerFontScale)
  const prevFontScaleRef = useRef(readerFontScale)

  const rowVirtualizer = useVirtualizer({
    count: messages.length,
    getScrollElement: () => scrollContainerRef.current,
    estimateSize: () => ESTIMATED_MESSAGE_HEIGHT,
    overscan: VIRTUAL_OVERSCAN,
    initialRect: FALLBACK_VIEWPORT_RECT,
    observeElementRect: observeViewportRect,
    getItemKey: (index) => messages[index]?.id ?? index,
  })

  // 阅读字号档位切换后重测虚拟列表行高，避免气泡重叠或留白漂移
  useEffect(() => {
    if (prevFontScaleRef.current === readerFontScale) return
    prevFontScaleRef.current = readerFontScale
    rowVirtualizer.measure()
  }, [readerFontScale, rowVirtualizer])

  const scrollToBottom = useCallback((behavior: ScrollBehavior = 'auto') => {
    const scroller = scrollContainerRef.current
    if (!scroller) return
    isFollowingBottomRef.current = true
    setShowScrollToBottom(false)
    if (typeof scroller.scrollTo === 'function') {
      scroller.scrollTo({ top: scroller.scrollHeight, behavior })
    } else {
      scroller.scrollTop = scroller.scrollHeight
    }
  }, [])

  const handleScroll = useCallback(() => {
    const scroller = scrollContainerRef.current
    if (!scroller) return
    const distanceToBottom = scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight
    const nearBottom = distanceToBottom <= AUTO_FOLLOW_BOTTOM_THRESHOLD
    isFollowingBottomRef.current = nearBottom
    setShowScrollToBottom(!nearBottom)
  }, [])

  useEffect(() => {
    if (!sessionId) return
    isFollowingBottomRef.current = true
    setShowScrollToBottom(false)
    scrollToBottom('auto')
  }, [sessionId, scrollToBottom])

  const lastMessageId = messages.at(-1)?.id ?? ''
  useEffect(() => {
    if (!isFollowingBottomRef.current) return
    if (!lastMessageId && messages.length === 0 && !isSessionStreaming) return
    scrollToBottom('auto')
  }, [messages.length, lastMessageId, isSessionStreaming, scrollToBottom])

  useEffect(() => {
    const tailEl = streamingTailRef.current
    if (!tailEl || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(() => {
      if (isFollowingBottomRef.current) {
        scrollToBottom('auto')
      }
    })
    observer.observe(tailEl)
    return () => {
      observer.disconnect()
    }
  }, [scrollToBottom])

  const virtualItems = rowVirtualizer.getVirtualItems()
  const totalHeight = rowVirtualizer.getTotalSize()

  return (
    <div className="relative flex min-h-0 flex-1 flex-col">
      <div
        ref={scrollContainerRef}
        onScroll={handleScroll}
        data-testid="chat-stream-scroll-viewport"
        className="flex-1 overflow-y-auto px-4 py-5 sm:px-6"
      >
        <div
          data-reader-font-scale={readerFontScale}
          className={cn('mx-auto flex w-full max-w-[855px] flex-col gap-2', READER_FONT_SCALE_CLASSES[readerFontScale])}
        >
          {isLoading && messages.length === 0 ? (
            <div role="status" className="flex flex-col gap-4 py-4" aria-busy="true" aria-label="正在加载对话消息">
              <Skeleton className="h-24 w-4/5" />
              <Skeleton className="ml-auto h-16 w-3/5" />
              <Skeleton className="h-28 w-5/6" />
            </div>
          ) : messages.length === 0 && !isSessionStreaming ? (
            <EmptyState
              icon={<MessageSquareText className="h-5 w-5" aria-hidden="true" />}
              title={`与 ${characterName} 开启第一段对话`}
              description="在下方输入你的开场台词或动作描写，模型将结合角色设定与挂载的世界书开启沉浸叙事。"
              className="my-8"
            />
          ) : (
            <VirtualTrack totalHeight={totalHeight}>
              {virtualItems.map((virtualRow) => {
                const msg = messages[virtualRow.index]
                if (!msg) return null
                return (
                  <VirtualRowBox
                    key={virtualRow.key}
                    index={virtualRow.index}
                    offsetY={virtualRow.start}
                    measureElement={rowVirtualizer.measureElement}
                  >
                    <MessageBlockRegistry
                      message={msg}
                      characterName={characterName}
                      characterAvatarUrl={characterAvatarUrl}
                      userName={userName}
                      onForkFromMessage={onForkFromMessage}
                      onTruncateUntilMessage={onTruncateUntilMessage}
                      onDeleteMessage={onDeleteMessage}
                      onSpeakMessage={onSpeakMessage}
                      onInspectWorldbook={onInspectWorldbook}
                    />
                  </VirtualRowBox>
                )
              })}
            </VirtualTrack>
          )}

          <div ref={streamingTailRef} className="w-full">
            <StreamingBubble
              sessionId={sessionId}
              characterName={characterName}
              characterAvatarUrl={characterAvatarUrl}
              userName={userName}
              onInspectWorldbook={onInspectWorldbook}
              onRetryLastPrompt={onRetryLastPrompt}
            />
          </div>
        </div>
      </div>

      {showScrollToBottom ? (
        <div className="pointer-events-none absolute right-5 bottom-4 z-10 flex justify-end">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => scrollToBottom('smooth')}
            aria-label="回到底部"
            className="pointer-events-auto rounded-full border-amber-400/35 bg-[#121216]/95 px-3.5 text-xs text-[var(--naro-amber-bright)] shadow-[0_8px_24px_rgba(0,0,0,0.5)] backdrop-blur-md hover:bg-[#1a1a22]"
          >
            <ArrowDown className="h-3.5 w-3.5" aria-hidden="true" />
            回到底部
          </Button>
        </div>
      ) : null}
    </div>
  )
}
