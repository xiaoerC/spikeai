import { type FormEvent, useEffect, useState } from 'react'
import { Button } from '@/components/primitives/Button'
import { FieldLabel, Input, Select, Textarea } from '@/components/primitives/Input'
import type { ApiSchema } from '@/types/api'

export type WorldBookEntryPosition = NonNullable<ApiSchema<'WorldBookEntryCreateRequest'>['position']>
export type WorldBookSelectiveLogic = NonNullable<ApiSchema<'WorldBookEntryCreateRequest'>['selective_logic']>

/** 词条注入锚点位置中文映射表。 */
export const WORLDBOOK_POSITION_LABELS: Record<WorldBookEntryPosition, string> = {
  before_char: '角色设定前',
  after_char: '角色设定后',
  before_an: '作者注前',
  after_an: '作者注后',
  at_depth: '指定对话深度',
}

const SELECTIVE_LOGIC_LABELS: Record<WorldBookSelectiveLogic, string> = {
  and_any: '同时命中任一次关键词',
  and_all: '同时命中全部次关键词',
  not_any: '排除任一次关键词',
  not_all: '排除全部次关键词',
}

function parseKeywordList(raw: string): string[] {
  const seen = new Set<string>()
  const result: string[] = []
  for (const part of raw.split(/[,，\n]/)) {
    const cleaned = part.trim()
    if (cleaned && !seen.has(cleaned)) {
      seen.add(cleaned)
      result.push(cleaned)
    }
  }
  return result
}

export interface WorldBookEntryFormProps {
  /** 待编辑的既有词条；缺省或为 null 时处于新建模式。 */
  initialEntry?: ApiSchema<'WorldBookEntryData'> | null
  /** 是否处于异步提交中。 */
  submitting?: boolean
  /** 提交已校验的词条载荷。 */
  onSubmit: (payload: ApiSchema<'WorldBookEntryCreateRequest'>) => Promise<void> | void
  /** 取消新建或编辑。 */
  onCancel: () => void
}

/**
 * 单轨世界书词条新增/编辑表单组件。
 * 支持主触发关键词、次级过滤关键词及逻辑、常驻注入开关、锚点位置与词条正文配置。
 */
export function WorldBookEntryForm({
  initialEntry = null,
  submitting = false,
  onSubmit,
  onCancel,
}: WorldBookEntryFormProps) {
  const [title, setTitle] = useState(initialEntry?.title ?? '')
  const [keysText, setKeysText] = useState((initialEntry?.keys ?? []).join(', '))
  const [secondaryKeysText, setSecondaryKeysText] = useState((initialEntry?.secondary_keys ?? []).join(', '))
  const [selective, setSelective] = useState(initialEntry?.selective ?? false)
  const [selectiveLogic, setSelectiveLogic] = useState<WorldBookSelectiveLogic>(
    initialEntry?.selective_logic ?? 'and_any',
  )
  const [constant, setConstant] = useState(initialEntry?.constant ?? false)
  const [position, setPosition] = useState<WorldBookEntryPosition>(initialEntry?.position ?? 'before_char')
  const [depth, setDepth] = useState(String(initialEntry?.depth ?? 4))
  const [insertionOrder, setInsertionOrder] = useState(String(initialEntry?.insertion_order ?? 100))
  const [enabled, setEnabled] = useState(initialEntry?.enabled ?? true)
  const [content, setContent] = useState(initialEntry?.content ?? '')
  const [contentError, setContentError] = useState<string | null>(null)

  useEffect(() => {
    setTitle(initialEntry?.title ?? '')
    setKeysText((initialEntry?.keys ?? []).join(', '))
    setSecondaryKeysText((initialEntry?.secondary_keys ?? []).join(', '))
    setSelective(initialEntry?.selective ?? false)
    setSelectiveLogic(initialEntry?.selective_logic ?? 'and_any')
    setConstant(initialEntry?.constant ?? false)
    setPosition(initialEntry?.position ?? 'before_char')
    setDepth(String(initialEntry?.depth ?? 4))
    setInsertionOrder(String(initialEntry?.insertion_order ?? 100))
    setEnabled(initialEntry?.enabled ?? true)
    setContent(initialEntry?.content ?? '')
    setContentError(null)
  }, [initialEntry])

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const cleanedContent = content.trim()
    if (!cleanedContent) {
      setContentError('请输入词条正文内容')
      return
    }
    setContentError(null)

    const parsedDepth = Number.parseInt(depth, 10)
    const parsedOrder = Number.parseInt(insertionOrder, 10)
    const secondaryKeys = parseKeywordList(secondaryKeysText)

    void onSubmit({
      title: title.trim(),
      keys: parseKeywordList(keysText),
      secondary_keys: secondaryKeys,
      selective: selective && secondaryKeys.length > 0,
      selective_logic: selectiveLogic,
      constant,
      position,
      depth: Number.isFinite(parsedDepth) ? Math.min(50, Math.max(0, parsedDepth)) : 4,
      insertion_order: Number.isFinite(parsedOrder) ? Math.min(10000, Math.max(0, parsedOrder)) : 100,
      enabled,
      content: cleanedContent,
    })
  }

  const isEditing = Boolean(initialEntry)

  return (
    <form
      onSubmit={handleSubmit}
      className="flex flex-col gap-3 rounded-xl border border-amber-400/25 bg-[#121216] p-3.5"
    >
      <div className="flex items-center justify-between gap-2">
        <h4 className="m-0 text-xs font-semibold text-[var(--naro-amber-bright)]">
          {isEditing ? '编辑世界书词条' : '新增世界书词条'}
        </h4>
        <span className="text-[11px] text-[var(--naro-text-muted)]">关键词支持中英文逗号分隔</span>
      </div>

      <div className="flex flex-col gap-1.5">
        <FieldLabel htmlFor="wb-entry-title" hint="用于列表识别">
          词条标题
        </FieldLabel>
        <Input
          id="wb-entry-title"
          value={title}
          maxLength={120}
          placeholder="如：黑曜石港海关禁令"
          onChange={(e) => setTitle(e.target.value)}
        />
      </div>

      <div className="flex flex-col gap-1.5">
        <FieldLabel htmlFor="wb-entry-keys" hint={constant ? '常驻词条无需关键词' : 'Aho-Corasick 毫秒触发'}>
          主关键词
        </FieldLabel>
        <Input
          id="wb-entry-keys"
          value={keysText}
          placeholder="星舰, 黑曜石港, 通行证"
          onChange={(e) => setKeysText(e.target.value)}
        />
      </div>

      <div className="flex flex-col gap-1.5">
        <FieldLabel htmlFor="wb-entry-secondary-keys" hint="可选次级过滤词">
          次关键词
        </FieldLabel>
        <Input
          id="wb-entry-secondary-keys"
          value={secondaryKeysText}
          placeholder="夜禁, 缉私队"
          onChange={(e) => setSecondaryKeysText(e.target.value)}
        />
      </div>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2">
        <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-[var(--naro-text-secondary)]">
          <input
            type="checkbox"
            checked={constant}
            onChange={(e) => setConstant(e.target.checked)}
            className="h-4 w-4 rounded accent-[var(--naro-amber)]"
          />
          常驻注入
        </label>
        <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-[var(--naro-text-secondary)]">
          <input
            type="checkbox"
            checked={selective}
            onChange={(e) => setSelective(e.target.checked)}
            className="h-4 w-4 rounded accent-[var(--naro-amber)]"
          />
          启用次关键词校验
        </label>
        <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-[var(--naro-text-secondary)]">
          <input
            type="checkbox"
            checked={enabled}
            onChange={(e) => setEnabled(e.target.checked)}
            className="h-4 w-4 rounded accent-[var(--naro-amber)]"
          />
          启用词条
        </label>
      </div>

      {selective ? (
        <div className="flex flex-col gap-1.5">
          <FieldLabel htmlFor="wb-entry-selective-logic">次关键词逻辑</FieldLabel>
          <Select
            id="wb-entry-selective-logic"
            value={selectiveLogic}
            onChange={(e) => setSelectiveLogic(e.target.value as WorldBookSelectiveLogic)}
          >
            {(Object.keys(SELECTIVE_LOGIC_LABELS) as WorldBookSelectiveLogic[]).map((logic) => (
              <option key={logic} value={logic}>
                {SELECTIVE_LOGIC_LABELS[logic]}
              </option>
            ))}
          </Select>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <FieldLabel htmlFor="wb-entry-position">注入位置</FieldLabel>
          <Select
            id="wb-entry-position"
            value={position}
            onChange={(e) => setPosition(e.target.value as WorldBookEntryPosition)}
          >
            {(Object.keys(WORLDBOOK_POSITION_LABELS) as WorldBookEntryPosition[]).map((pos) => (
              <option key={pos} value={pos}>
                {WORLDBOOK_POSITION_LABELS[pos]}
              </option>
            ))}
          </Select>
        </div>

        <div className="flex flex-col gap-1.5">
          <FieldLabel htmlFor="wb-entry-order" hint="越小越优先">
            插入权重
          </FieldLabel>
          <Input
            id="wb-entry-order"
            type="number"
            min={0}
            max={10000}
            value={insertionOrder}
            onChange={(e) => setInsertionOrder(e.target.value)}
          />
        </div>
      </div>

      {position === 'at_depth' ? (
        <div className="flex flex-col gap-1.5">
          <FieldLabel htmlFor="wb-entry-depth" hint="0-50，从最新消息倒数">
            注入深度
          </FieldLabel>
          <Input
            id="wb-entry-depth"
            type="number"
            min={0}
            max={50}
            value={depth}
            onChange={(e) => setDepth(e.target.value)}
          />
        </div>
      ) : null}

      <div className="flex flex-col gap-1.5">
        <FieldLabel htmlFor="wb-entry-content" required>
          词条正文
        </FieldLabel>
        <Textarea
          id="wb-entry-content"
          rows={4}
          value={content}
          hasError={Boolean(contentError)}
          placeholder="填写命中后注入叙事上下文的世界观设定正文…"
          onChange={(e) => {
            setContent(e.target.value)
            if (contentError) setContentError(null)
          }}
        />
        {contentError ? <p className="m-0 text-xs text-[var(--naro-danger)]">{contentError}</p> : null}
      </div>

      <div className="flex items-center justify-end gap-2 pt-1">
        <Button variant="ghost" size="sm" disabled={submitting} onClick={onCancel}>
          取消
        </Button>
        <Button type="submit" variant="primary" size="sm" loading={submitting}>
          {isEditing ? '保存修改' : '添加词条'}
        </Button>
      </div>
    </form>
  )
}
