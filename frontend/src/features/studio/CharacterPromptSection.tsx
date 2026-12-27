import { BookOpen, FileCode2, Plus, SlidersHorizontal, Sparkles, Trash2, Wand2 } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { SurfaceCard } from '@/components/primitives/Card'
import { FieldLabel, Select, Textarea } from '@/components/primitives/Input'
import {
  ADVANCED_PROMPT_FIELDS,
  CORE_NARRATIVE_FIELDS,
  createGreetingItem,
  MAX_ALT_GREETINGS,
  type NarrativeTextareaSpec,
  PROLOGUE_THEME_OPTIONS,
  type PrologueTheme,
  type StudioFormState,
} from '@/features/studio/studioConstants'
import { previewCharacterPrologue } from '@/services/characterApi'
import { extractErrorMessage } from '@/services/http'
import { cn } from '@/utils/cn'

export interface CharacterPromptSectionProps {
  form: StudioFormState
  onChange: <K extends keyof StudioFormState>(field: K, value: StudioFormState[K]) => void
  disabled?: boolean
}

function renderNarrativeGrid(
  specs: ReadonlyArray<NarrativeTextareaSpec>,
  form: StudioFormState,
  disabled: boolean,
  onChange: CharacterPromptSectionProps['onChange'],
) {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
      {specs.map((spec) => (
        <div key={spec.id} className={cn('flex flex-col gap-1.5', !spec.halfWidth && 'sm:col-span-2')}>
          <FieldLabel htmlFor={spec.id} hint={spec.hint}>
            {spec.label}
          </FieldLabel>
          <Textarea
            id={spec.id}
            rows={spec.rows}
            value={form[spec.field]}
            disabled={disabled}
            placeholder={spec.placeholder}
            onChange={(e) => onChange(spec.field, e.target.value)}
          />
        </div>
      ))}
    </div>
  )
}

/**
 * 创作工坊叙事设定、备用开场白列表、高阶提示词与安全序言 HTML 生成分区。
 */
export function CharacterPromptSection({ form, onChange, disabled = false }: CharacterPromptSectionProps) {
  const [prologueTheme, setPrologueTheme] = useState<PrologueTheme>('obsidian_amber')
  const [generatingPrologue, setGeneratingPrologue] = useState(false)

  const handleAddAltGreeting = () => {
    if (form.alternate_greetings.length >= MAX_ALT_GREETINGS) {
      toast.error(`备用开场白最多保留 ${MAX_ALT_GREETINGS} 条`)
      return
    }
    onChange('alternate_greetings', [...form.alternate_greetings, createGreetingItem('')])
  }

  const handleGeneratePrologue = async () => {
    if (!form.name.trim()) {
      toast.error('请先填写角色名称，再生成安全序言')
      return
    }
    setGeneratingPrologue(true)
    try {
      const result = await previewCharacterPrologue({
        name: form.name.trim(),
        tagline: form.tagline.trim(),
        description: form.description,
        personality: form.personality,
        scenario: form.scenario,
        first_message: form.first_message,
        tags: form.tags,
        theme: prologueTheme,
      })
      onChange('prologue_html', result.prologue_html)
      toast.success('已生成安全序言 HTML，可在右侧切换「安全序言预览」查看')
    } catch (err) {
      toast.error(extractErrorMessage(err, '安全序言生成失败，请稍后重试'))
    } finally {
      setGeneratingPrologue(false)
    }
  }

  return (
    <>
      <SurfaceCard className="flex flex-col gap-4">
        <div className="flex items-center gap-2">
          <BookOpen className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
          <h2 className="m-0 text-sm font-semibold text-[var(--naro-text)]">叙事设定与开场白</h2>
        </div>

        {renderNarrativeGrid(CORE_NARRATIVE_FIELDS, form, disabled, onChange)}

        <div className="flex flex-col gap-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <FieldLabel hint={`${form.alternate_greetings.length} / ${MAX_ALT_GREETINGS} 条`}>备用开场白</FieldLabel>
            <Button
              variant="ghost"
              size="sm"
              disabled={disabled || form.alternate_greetings.length >= MAX_ALT_GREETINGS}
              onClick={handleAddAltGreeting}
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              添加备用开场白
            </Button>
          </div>
          {form.alternate_greetings.map((item, idx) => (
            <div
              key={item.id}
              className="flex flex-col gap-1.5 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-[var(--naro-text-secondary)] tabular-nums">
                  备用开场白 #{idx + 1}
                </span>
                <Button
                  variant="subtle"
                  size="sm"
                  aria-label={`删除备用开场白 ${idx + 1}`}
                  disabled={disabled}
                  onClick={() =>
                    onChange(
                      'alternate_greetings',
                      form.alternate_greetings.filter((greeting) => greeting.id !== item.id),
                    )
                  }
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  移除
                </Button>
              </div>
              <Textarea
                rows={3}
                value={item.text}
                disabled={disabled}
                placeholder="输入另一条剧情开篇或分支情境…"
                onChange={(e) =>
                  onChange(
                    'alternate_greetings',
                    form.alternate_greetings.map((greeting) =>
                      greeting.id === item.id ? { ...greeting, text: e.target.value } : greeting,
                    ),
                  )
                }
              />
            </div>
          ))}
        </div>
      </SurfaceCard>

      <SurfaceCard className="flex flex-col gap-4">
        <div className="flex items-center gap-2">
          <SlidersHorizontal className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
          <h2 className="m-0 text-sm font-semibold text-[var(--naro-text)]">高阶提示词与安全序言</h2>
        </div>

        {renderNarrativeGrid(ADVANCED_PROMPT_FIELDS, form, disabled, onChange)}

        <div className="flex flex-col gap-2.5 rounded-xl border border-amber-400/20 bg-white/[0.02] p-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <FileCode2 className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
              <span className="text-xs font-semibold text-[var(--naro-text)]">安全展示序言 HTML</span>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Select
                aria-label="选择安全序言主题"
                value={prologueTheme}
                disabled={disabled || generatingPrologue}
                className="h-8 w-auto min-w-32 text-xs"
                onChange={(e) => setPrologueTheme(e.target.value as PrologueTheme)}
              >
                {PROLOGUE_THEME_OPTIONS.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </Select>
              <Button
                variant="amber"
                size="sm"
                loading={generatingPrologue}
                disabled={disabled}
                onClick={() => {
                  void handleGeneratePrologue()
                }}
              >
                <Wand2 className="h-3.5 w-3.5" aria-hidden="true" />
                生成安全序言
              </Button>
            </div>
          </div>
          <Textarea
            id="studio-prologue-html"
            aria-label="安全序言 HTML 内容"
            rows={4}
            value={form.prologue_html}
            disabled={disabled}
            placeholder="可点击上方「生成安全序言」自动装配，或直接微调白名单 HTML 片段（渲染时经 SafeHtml 严格净化）"
            className="font-mono text-xs"
            onChange={(e) => onChange('prologue_html', e.target.value)}
          />
          <p className="m-0 flex items-center gap-1.5 text-[11px] text-[var(--naro-text-muted)]">
            <Sparkles className="h-3 w-3 shrink-0 text-[var(--naro-amber)]" aria-hidden="true" />
            <span>所有序言内容均经后端转义并由前端 SafeHtml 严格白名单净化，脚本与内联样式将被自动剔除。</span>
          </p>
        </div>
      </SurfaceCard>
    </>
  )
}
