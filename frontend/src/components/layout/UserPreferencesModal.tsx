import { BookOpen, Check, RotateCcw, ShieldCheck, Volume2 } from 'lucide-react'
import { AdaptiveSheet } from '@/components/primitives/AdaptiveSheet'
import { Button } from '@/components/primitives/Button'
import { Badge } from '@/components/primitives/Card'
import {
  type BackdropDimmerLevel,
  type ContentZonePreference,
  DEFAULT_USER_PREFERENCES,
  type ReaderFontScale,
  useUiStore,
} from '@/stores/uiStore'
import { cn } from '@/utils/cn'

export interface UserPreferencesModalProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

interface ContentZoneOption {
  value: ContentZonePreference
  label: string
  code: string
  description: string
}

interface ChoiceOption<T extends string> {
  value: T
  label: string
  hint: string
}

const CONTENT_ZONE_OPTIONS: ReadonlyArray<ContentZoneOption> = [
  {
    value: 'story',
    label: '全年龄剧情卡',
    code: 'story',
    description: '默认仅展示全年龄剧情向角色，过滤成人分区内容',
  },
  {
    value: 'all',
    label: '全部分区',
    code: 'all',
    description: '同时浏览剧情与成人绅士全部分区作品',
  },
  {
    value: 'nsfw',
    label: '成人绅士卡',
    code: 'nsfw',
    description: '默认聚焦成人向绅士分区角色与对应筛选视图',
  },
]

const READER_FONT_OPTIONS: ReadonlyArray<ChoiceOption<ReaderFontScale>> = [
  { value: 'compact', label: '紧凑', hint: '高信息密度' },
  { value: 'standard', label: '标准', hint: '默认推荐' },
  { value: 'comfortable', label: '舒适', hint: '长文护眼' },
]

const BACKDROP_DIMMER_OPTIONS: ReadonlyArray<ChoiceOption<BackdropDimmerLevel>> = [
  { value: 'soft', label: '通透', hint: '凸显角色立绘' },
  { value: 'balanced', label: '均衡', hint: '氛围与可读兼顾' },
  { value: 'deep', label: '深邃', hint: '高对比暗幕沉浸' },
]

/**
 * 全局用户偏好设置弹窗（基于 AdaptiveSheet）：
 * 管理默认内容分区、剧场阅读字号与遮罩浓度、语音自动播报偏好，所有变更实时生效并持久化至本地存储。
 */
export function UserPreferencesModal({ open, onOpenChange }: UserPreferencesModalProps) {
  const preferences = useUiStore((state) => state.preferences)
  const updatePreferences = useUiStore((state) => state.updatePreferences)
  const resetPreferences = useUiStore((state) => state.resetPreferences)

  const isDefault =
    preferences.contentZone === DEFAULT_USER_PREFERENCES.contentZone &&
    preferences.readerFontScale === DEFAULT_USER_PREFERENCES.readerFontScale &&
    preferences.backdropDimmer === DEFAULT_USER_PREFERENCES.backdropDimmer &&
    preferences.autoPlayTts === DEFAULT_USER_PREFERENCES.autoPlayTts

  return (
    <AdaptiveSheet
      open={open}
      onOpenChange={onOpenChange}
      desktopVariant="modal"
      title="全局偏好设置"
      description="所有更改立即生效并自动保存至本机，随时可一键恢复默认。"
      className="max-h-[85dvh] max-w-lg"
    >
      <div className="flex flex-col gap-5">
        <section aria-label="内容分区默认策略" className="flex flex-col gap-2.5">
          <div className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-[var(--naro-text-secondary)]">
            <ShieldCheck className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />
            <span>内容分区默认策略</span>
          </div>
          <div role="group" aria-label="内容分区默认策略选项" className="flex flex-col gap-2">
            {CONTENT_ZONE_OPTIONS.map((option) => {
              const active = preferences.contentZone === option.value
              return (
                <Button
                  key={option.value}
                  variant="subtle"
                  size="md"
                  aria-pressed={active}
                  onClick={() => updatePreferences({ contentZone: option.value })}
                  className={cn(
                    'h-auto w-full items-center justify-between gap-3 rounded-xl border px-3.5 py-3 text-left whitespace-normal',
                    active
                      ? 'border-amber-400/45 bg-[var(--naro-amber-soft)] text-[var(--naro-text)]'
                      : 'border-white/[0.08] bg-white/[0.03] text-[var(--naro-text-secondary)] hover:border-white/[0.16] hover:bg-white/[0.06]',
                  )}
                >
                  <div className="flex min-w-0 flex-col gap-0.5">
                    <span className="inline-flex items-center gap-2 text-sm font-medium text-[var(--naro-text)]">
                      <span>{option.label}</span>
                      <Badge tone={active ? 'amber' : 'outline'} className="font-mono text-[10px]">
                        {option.code}
                      </Badge>
                    </span>
                    <span className="text-xs text-[var(--naro-text-muted)]">{option.description}</span>
                  </div>
                  <span
                    aria-hidden="true"
                    className={cn(
                      'flex h-5 w-5 shrink-0 items-center justify-center rounded-full border transition-colors',
                      active
                        ? 'border-amber-400 bg-amber-400 text-[#09090b]'
                        : 'border-white/[0.18] bg-transparent text-transparent',
                    )}
                  >
                    <Check className="h-3 w-3" />
                  </span>
                </Button>
              )
            })}
          </div>
        </section>

        <section aria-label="剧场阅读体验" className="flex flex-col gap-3.5 border-t border-white/[0.08] pt-4">
          <div className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-[var(--naro-text-secondary)]">
            <BookOpen className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />
            <span>剧场阅读体验</span>
          </div>

          <div className="flex flex-col gap-2">
            <span className="text-xs text-[var(--naro-text-muted)]">字号档位</span>
            <div role="group" aria-label="字号档位选项" className="grid grid-cols-3 gap-2">
              {READER_FONT_OPTIONS.map((option) => {
                const active = preferences.readerFontScale === option.value
                return (
                  <Button
                    key={option.value}
                    variant="subtle"
                    size="sm"
                    aria-pressed={active}
                    onClick={() => updatePreferences({ readerFontScale: option.value })}
                    className={cn(
                      'h-auto flex-col gap-0.5 rounded-xl border px-2.5 py-2.5',
                      active
                        ? 'border-amber-400/45 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]'
                        : 'border-white/[0.08] bg-white/[0.03] text-[var(--naro-text-secondary)] hover:border-white/[0.16]',
                    )}
                  >
                    <span className="text-xs font-semibold">{option.label}</span>
                    <span className="text-[10px] text-[var(--naro-text-muted)]">{option.hint}</span>
                  </Button>
                )
              })}
            </div>
          </div>

          <div className="flex flex-col gap-2">
            <span className="text-xs text-[var(--naro-text-muted)]">背景遮罩浓度</span>
            <div role="group" aria-label="背景遮罩浓度选项" className="grid grid-cols-3 gap-2">
              {BACKDROP_DIMMER_OPTIONS.map((option) => {
                const active = preferences.backdropDimmer === option.value
                return (
                  <Button
                    key={option.value}
                    variant="subtle"
                    size="sm"
                    aria-pressed={active}
                    onClick={() => updatePreferences({ backdropDimmer: option.value })}
                    className={cn(
                      'h-auto flex-col gap-0.5 rounded-xl border px-2.5 py-2.5',
                      active
                        ? 'border-amber-400/45 bg-[var(--naro-amber-soft)] text-[var(--naro-amber-bright)]'
                        : 'border-white/[0.08] bg-white/[0.03] text-[var(--naro-text-secondary)] hover:border-white/[0.16]',
                    )}
                  >
                    <span className="text-xs font-semibold">{option.label}</span>
                    <span className="text-[10px] text-[var(--naro-text-muted)]">{option.hint}</span>
                  </Button>
                )
              })}
            </div>
          </div>
        </section>

        <section aria-label="语音与音频" className="flex flex-col gap-2.5 border-t border-white/[0.08] pt-4">
          <div className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-[var(--naro-text-secondary)]">
            <Volume2 className="h-3.5 w-3.5 text-[var(--naro-amber-bright)]" aria-hidden="true" />
            <span>语音与音频</span>
          </div>

          <Button
            variant="subtle"
            size="md"
            role="switch"
            aria-checked={preferences.autoPlayTts}
            aria-label="自动语音播报"
            onClick={() => updatePreferences({ autoPlayTts: !preferences.autoPlayTts })}
            className={cn(
              'h-auto w-full items-center justify-between gap-3 rounded-xl border px-3.5 py-3 text-left whitespace-normal',
              preferences.autoPlayTts
                ? 'border-amber-400/45 bg-[var(--naro-amber-soft)] text-[var(--naro-text)]'
                : 'border-white/[0.08] bg-white/[0.03] text-[var(--naro-text-secondary)] hover:border-white/[0.16]',
            )}
          >
            <div className="flex min-w-0 flex-col gap-0.5">
              <span className="text-sm font-medium text-[var(--naro-text)]">自动语音播报</span>
              <span className="text-xs text-[var(--naro-text-muted)]">剧场对话收到新回复后自动合成并朗读角色语音</span>
            </div>
            <Badge tone={preferences.autoPlayTts ? 'amber' : 'outline'} className="shrink-0">
              {preferences.autoPlayTts ? '已开启' : '已关闭'}
            </Badge>
          </Button>
        </section>

        <div className="flex items-center justify-between gap-2 border-t border-white/[0.08] pt-4">
          <Button variant="ghost" size="md" onClick={resetPreferences} disabled={isDefault}>
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            恢复默认偏好
          </Button>
          <Button variant="primary" size="md" onClick={() => onOpenChange(false)}>
            完成
          </Button>
        </div>
      </div>
    </AdaptiveSheet>
  )
}
