import { BookMarked, Plus, Trash2 } from 'lucide-react'
import { Button } from '@/components/primitives/Button'
import { Input, Select, Textarea } from '@/components/primitives/Input'
import type { ApiSchema } from '@/types/api'

export type ReplacementScope = NonNullable<ApiSchema<'TextReplacementRule'>['scope']>

export interface MemoryBlockDraft {
  id: string
  title: string
  content: string
  enabled: boolean
  priority: number
}

export interface TextReplacementDraft {
  uid: string
  pattern: string
  replacement: string
  scope: ReplacementScope
  is_regex: boolean
  enabled: boolean
}

export interface ControlMemorySectionProps {
  memoryBlocks: MemoryBlockDraft[]
  textReplacements: TextReplacementDraft[]
  onAddMemoryBlock: () => void
  onUpdateMemoryBlock: (id: string, patch: Partial<MemoryBlockDraft>) => void
  onDeleteMemoryBlock: (id: string) => void
  onAddReplacement: () => void
  onUpdateReplacement: (uid: string, patch: Partial<TextReplacementDraft>) => void
  onDeleteReplacement: (uid: string) => void
}

/**
 * 主控台长期记忆块与词表替换规则子面板。
 * 支持新增、启停、优先级与作用范围切换及单项删除。
 */
export function ControlMemorySection({
  memoryBlocks,
  textReplacements,
  onAddMemoryBlock,
  onUpdateMemoryBlock,
  onDeleteMemoryBlock,
  onAddReplacement,
  onUpdateReplacement,
  onDeleteReplacement,
}: ControlMemorySectionProps) {
  return (
    <div className="flex flex-col gap-4">
      <section className="flex flex-col gap-2.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <BookMarked className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
            <h3 className="m-0 text-xs font-semibold text-[var(--naro-text)]">长期记忆块（{memoryBlocks.length}）</h3>
          </div>
          <Button variant="ghost" size="sm" onClick={onAddMemoryBlock} className="h-7 px-2.5 text-xs">
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            新增记忆块
          </Button>
        </div>

        {memoryBlocks.length === 0 ? (
          <p className="m-0 rounded-xl border border-dashed border-white/[0.08] bg-white/[0.02] px-3 py-4 text-center text-xs text-[var(--naro-text-muted)]">
            暂无置顶长期记忆块，新增后将按优先级注入每轮叙事上下文。
          </p>
        ) : (
          <div className="flex flex-col gap-2.5">
            {memoryBlocks.map((block) => (
              <div
                key={block.id}
                className="flex flex-col gap-2 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3"
              >
                <div className="flex items-center gap-1.5">
                  <Input
                    aria-label="记忆块标题"
                    value={block.title}
                    onChange={(e) => onUpdateMemoryBlock(block.id, { title: e.target.value })}
                    placeholder="记忆标题（如：关键约定）"
                    className="h-8 flex-1 text-xs"
                  />
                  <Button
                    variant={block.enabled ? 'amber' : 'ghost'}
                    size="sm"
                    onClick={() => onUpdateMemoryBlock(block.id, { enabled: !block.enabled })}
                    className="h-8 px-2 text-xs"
                  >
                    {block.enabled ? '启用' : '停用'}
                  </Button>
                  <Button
                    variant="danger"
                    size="icon"
                    aria-label="删除记忆块"
                    onClick={() => onDeleteMemoryBlock(block.id)}
                    className="h-8 w-8"
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  </Button>
                </div>
                <Textarea
                  aria-label="记忆块正文"
                  value={block.content}
                  onChange={(e) => onUpdateMemoryBlock(block.id, { content: e.target.value })}
                  placeholder="填写需要角色始终铭记的设定或剧情事实..."
                  className="min-h-16 text-xs"
                />
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="flex flex-col gap-2.5">
        <div className="flex items-center justify-between gap-2">
          <h3 className="m-0 text-xs font-semibold text-[var(--naro-text)]">
            词表替换规则（{textReplacements.length}）
          </h3>
          <Button variant="ghost" size="sm" onClick={onAddReplacement} className="h-7 px-2.5 text-xs">
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            新增替换规则
          </Button>
        </div>

        {textReplacements.length === 0 ? (
          <p className="m-0 rounded-xl border border-dashed border-white/[0.08] bg-white/[0.02] px-3 py-4 text-center text-xs text-[var(--naro-text-muted)]">
            暂无词表替换规则，可用于统一译名、纠正口癖或规范专有名词。
          </p>
        ) : (
          <div className="flex flex-col gap-2.5">
            {textReplacements.map((rule) => (
              <div
                key={rule.uid}
                className="flex flex-col gap-2 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3"
              >
                <div className="grid grid-cols-2 gap-1.5">
                  <Input
                    aria-label="匹配模式"
                    value={rule.pattern}
                    onChange={(e) => onUpdateReplacement(rule.uid, { pattern: e.target.value })}
                    placeholder="匹配原文或正则"
                    className="h-8 text-xs"
                  />
                  <Input
                    aria-label="替换文本"
                    value={rule.replacement}
                    onChange={(e) => onUpdateReplacement(rule.uid, { replacement: e.target.value })}
                    placeholder="替换为目标文本"
                    className="h-8 text-xs"
                  />
                </div>
                <div className="flex flex-wrap items-center justify-between gap-1.5">
                  <Select
                    aria-label="替换作用范围"
                    value={rule.scope}
                    onChange={(e) => onUpdateReplacement(rule.uid, { scope: e.target.value as ReplacementScope })}
                    className="h-8 w-28 text-xs"
                  >
                    <option value="both">输入与输出</option>
                    <option value="input">仅输入</option>
                    <option value="output">仅输出</option>
                  </Select>
                  <div className="flex items-center gap-1.5">
                    <Button
                      variant={rule.is_regex ? 'amber' : 'ghost'}
                      size="sm"
                      onClick={() => onUpdateReplacement(rule.uid, { is_regex: !rule.is_regex })}
                      className="h-8 px-2 text-xs"
                    >
                      {rule.is_regex ? '正则' : '纯文本'}
                    </Button>
                    <Button
                      variant={rule.enabled ? 'amber' : 'ghost'}
                      size="sm"
                      onClick={() => onUpdateReplacement(rule.uid, { enabled: !rule.enabled })}
                      className="h-8 px-2 text-xs"
                    >
                      {rule.enabled ? '启用' : '停用'}
                    </Button>
                    <Button
                      variant="danger"
                      size="icon"
                      aria-label="删除替换规则"
                      onClick={() => onDeleteReplacement(rule.uid)}
                      className="h-8 w-8"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    </Button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}
