import { Loader2, Music, Pause, Play, Square, Volume2, VolumeX } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Button } from '@/components/primitives/Button'
import { Select } from '@/components/primitives/Input'
import { synthesizeTTSAudio } from '@/services/chatWorkbenchApi'
import { extractErrorMessage } from '@/services/http'
import type { ApiSchema } from '@/types/api'

const MAX_TTS_CHAR_LENGTH = 500

type PlaybackStatus = 'idle' | 'loading' | 'playing' | 'paused' | 'error'

export interface MediaAudioBarProps {
  sessionId: string
  voices: ApiSchema<'TTSVoiceItem'>[]
  selectedVoice: string
  bgmEnabled: boolean
  speakingText: string | null
  onClearSpeaking: () => void
  onSelectVoice: (voiceId: string) => void
  onToggleBgm: (enabled: boolean) => void
}

/**
 * 对话工作台 TTS 语音播放与环境音 BGM 控制条：
 * 严格管理 `Audio` 播放实例与 `URL.createObjectURL` 生命周期，在切换文本或卸载时同步 `pause()` 并 `revokeObjectURL`。
 */
export function MediaAudioBar({
  sessionId,
  voices,
  selectedVoice,
  bgmEnabled,
  speakingText,
  onClearSpeaking,
  onSelectVoice,
  onToggleBgm,
}: MediaAudioBarProps) {
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const objectUrlRef = useRef<string | null>(null)
  const requestAbortRef = useRef<AbortController | null>(null)
  const onClearSpeakingRef = useRef(onClearSpeaking)
  onClearSpeakingRef.current = onClearSpeaking

  const [status, setStatus] = useState<PlaybackStatus>('idle')
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  const cleanupAudioResource = useCallback(() => {
    if (requestAbortRef.current) {
      requestAbortRef.current.abort()
      requestAbortRef.current = null
    }
    const audio = audioRef.current
    if (audio) {
      audio.pause()
      audio.removeAttribute('src')
      if (typeof audio.load === 'function') {
        audio.load()
      }
    }
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current)
      objectUrlRef.current = null
    }
  }, [])

  useEffect(() => {
    const normalizedText = speakingText?.trim() ?? ''
    cleanupAudioResource()
    setErrorMessage(null)

    if (!sessionId || !normalizedText) {
      setStatus('idle')
      return
    }

    let cancelled = false
    const controller = new AbortController()
    requestAbortRef.current = controller
    setStatus('loading')

    const synthesizeAndPlay = async () => {
      try {
        const blob = await synthesizeTTSAudio(
          {
            text: normalizedText.slice(0, MAX_TTS_CHAR_LENGTH),
            voice: selectedVoice || undefined,
          },
          controller.signal,
        )
        if (cancelled) return

        const url = URL.createObjectURL(blob)
        objectUrlRef.current = url

        const audio = audioRef.current
        if (!audio) {
          URL.revokeObjectURL(url)
          objectUrlRef.current = null
          setStatus('idle')
          return
        }

        audio.src = url
        try {
          await audio.play()
          if (!cancelled) {
            setStatus('playing')
          }
        } catch {
          if (!cancelled) {
            setStatus('paused')
          }
        }
      } catch (err) {
        if (cancelled || controller.signal.aborted) return
        setStatus('error')
        setErrorMessage(extractErrorMessage(err, '语音合成失败，请稍后重试'))
      }
    }

    void synthesizeAndPlay()

    return () => {
      cancelled = true
      cleanupAudioResource()
    }
  }, [cleanupAudioResource, selectedVoice, sessionId, speakingText])

  const handleStopSpeaking = useCallback(() => {
    cleanupAudioResource()
    setStatus('idle')
    setErrorMessage(null)
    onClearSpeaking()
  }, [cleanupAudioResource, onClearSpeaking])

  const handleTogglePlayPause = useCallback(async () => {
    const audio = audioRef.current
    if (!audio || !objectUrlRef.current) return
    if (status === 'playing') {
      audio.pause()
      setStatus('paused')
      return
    }
    try {
      await audio.play()
      setStatus('playing')
    } catch {
      setStatus('error')
      setErrorMessage('浏览器限制了自动播放，请重新点击播放')
    }
  }, [status])

  const previewText = speakingText?.trim() ?? ''

  return (
    <div
      data-session-audio={sessionId}
      className="flex flex-wrap items-center justify-between gap-2.5 border-b border-white/[0.08] bg-[#0e0e13]/90 px-4 py-2 text-xs backdrop-blur-md sm:px-6"
    >
      <audio
        ref={audioRef}
        className="hidden"
        onEnded={() => {
          cleanupAudioResource()
          setStatus('idle')
          onClearSpeakingRef.current()
        }}
        onError={() => {
          if (!objectUrlRef.current) return
          cleanupAudioResource()
          setStatus('error')
          setErrorMessage('音频流播放失败，请尝试切换音色')
        }}
      >
        <track kind="captions" />
      </audio>

      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
        <div className="flex items-center gap-1.5 text-[var(--naro-text-secondary)]">
          <Volume2 className="h-3.5 w-3.5 shrink-0 text-[var(--naro-amber-bright)]" aria-hidden="true" />
          <label htmlFor={`tts-voice-${sessionId}`} className="sr-only">
            选择朗读音色
          </label>
          <Select
            id={`tts-voice-${sessionId}`}
            value={selectedVoice}
            onChange={(event) => onSelectVoice(event.target.value)}
            aria-label="选择朗读音色"
            className="h-8 w-auto min-w-36 rounded-lg px-2.5 text-xs"
          >
            {voices.length === 0 ? (
              <option value={selectedVoice || 'zh-CN-XiaoxiaoNeural'}>默认中文女声</option>
            ) : (
              voices.map((voice) => (
                <option key={voice.voice_id} value={voice.voice_id}>
                  {voice.display_name} ({voice.locale})
                </option>
              ))
            )}
          </Select>
        </div>

        {status === 'loading' ? (
          <div className="flex items-center gap-2 text-amber-200">
            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            <span>正在合成语音…</span>
            <Button variant="subtle" size="sm" className="h-7 px-2 text-xs" onClick={handleStopSpeaking}>
              取消
            </Button>
          </div>
        ) : status === 'playing' || status === 'paused' ? (
          <div className="flex min-w-0 items-center gap-1.5">
            <Button
              variant="ghost"
              size="sm"
              className="h-7 px-2.5 text-xs"
              aria-label={status === 'playing' ? '暂停朗读' : '继续朗读'}
              onClick={() => void handleTogglePlayPause()}
            >
              {status === 'playing' ? (
                <Pause className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <Play className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              {status === 'playing' ? '暂停' : '继续'}
            </Button>
            <Button
              variant="danger"
              size="sm"
              className="h-7 px-2.5 text-xs"
              aria-label="停止朗读"
              onClick={handleStopSpeaking}
            >
              <Square className="h-3 w-3 fill-current" aria-hidden="true" />
              停止朗读
            </Button>
            {previewText ? (
              <span className="hidden max-w-64 truncate text-[11px] text-[var(--naro-text-muted)] md:inline">
                {previewText}
              </span>
            ) : null}
          </div>
        ) : status === 'error' && errorMessage ? (
          <div role="alert" className="flex items-center gap-2 text-[var(--naro-danger)]">
            <span>{errorMessage}</span>
            <Button variant="subtle" size="sm" className="h-7 px-2 text-xs" onClick={handleStopSpeaking}>
              关闭
            </Button>
          </div>
        ) : (
          <span className="hidden text-[11px] text-[var(--naro-text-muted)] sm:inline">
            点击任意消息上的「朗读」即可试听角色配音
          </span>
        )}
      </div>

      <Button
        variant={bgmEnabled ? 'amber' : 'ghost'}
        size="sm"
        aria-pressed={bgmEnabled}
        aria-label={bgmEnabled ? '关闭环境音 BGM' : '开启环境音 BGM'}
        onClick={() => onToggleBgm(!bgmEnabled)}
        className="h-8 rounded-full px-3 text-xs"
      >
        {bgmEnabled ? (
          <Music className="h-3.5 w-3.5" aria-hidden="true" />
        ) : (
          <VolumeX className="h-3.5 w-3.5" aria-hidden="true" />
        )}
        <span>{bgmEnabled ? '环境音：开' : '环境音：关'}</span>
      </Button>
    </div>
  )
}
