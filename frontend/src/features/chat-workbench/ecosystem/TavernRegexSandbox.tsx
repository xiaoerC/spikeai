import { useMutation } from '@tanstack/react-query'
import { AlertTriangle, ChevronDown, ChevronUp, ShieldAlert, Terminal } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/primitives/Button'
import { Badge } from '@/components/primitives/Card'
import { FieldLabel, Input, Textarea } from '@/components/primitives/Input'
import { testTavernRegex } from '@/services/ecosystemApi'
import { extractErrorMessage } from '@/services/http'
import type { ApiSchema } from '@/types/api'

/**
 * 酒馆 0.2s 防 ReDoS 安全正则调试沙箱折叠卡片。
 * 支持输入正则表达式、标志位、替换模板与测试样本，实时展示替换输出、命中次数、执行耗时及超时熔断告警。
 */
export function TavernRegexSandbox() {
  const [sandboxOpen, setSandboxOpen] = useState(false)
  const [regexPattern, setRegexPattern] = useState('')
  const [regexFlags, setRegexFlags] = useState('i')
  const [regexReplacement, setRegexReplacement] = useState('')
  const [regexSample, setRegexSample] = useState('')
  const [regexResult, setRegexResult] = useState<ApiSchema<'RegexTestResult'> | null>(null)

  const regexMutation = useMutation({
    mutationFn: (payload: ApiSchema<'RegexTestRequest'>) => testTavernRegex(payload),
    onSuccess: (res) => setRegexResult(res),
    onError: (err) => toast.error(extractErrorMessage(err, '执行正则测试失败')),
  })

  const handleRunRegex = () => {
    const cleanedPattern = regexPattern.trim()
    if (!cleanedPattern) {
      toast.error('请输入待测正则表达式')
      return
    }
    regexMutation.mutate({
      pattern: cleanedPattern,
      flags: regexFlags.trim(),
      replacement: regexReplacement,
      sample_text: regexSample,
    })
  }

  return (
    <section
      aria-label="安全正则沙箱"
      className="flex flex-col gap-3 rounded-2xl border border-white/[0.1] bg-[#0e0e12] p-3.5"
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Terminal className="h-4 w-4 text-[var(--naro-amber-bright)]" aria-hidden="true" />
          <span className="text-xs font-semibold text-[var(--naro-text)]">安全正则沙箱</span>
          <Badge tone="outline">0.2s 熔断</Badge>
        </div>
        <Button variant="subtle" size="sm" onClick={() => setSandboxOpen((prev) => !prev)}>
          {sandboxOpen ? (
            <>
              收起沙箱
              <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
            </>
          ) : (
            <>
              展开测试
              <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
            </>
          )}
        </Button>
      </div>

      {sandboxOpen ? (
        <div className="flex flex-col gap-2.5 border-t border-white/[0.06] pt-3">
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
            <div className="flex flex-col gap-1 sm:col-span-2">
              <FieldLabel htmlFor="regex-pattern" required>
                正则表达式
              </FieldLabel>
              <Input
                id="regex-pattern"
                value={regexPattern}
                placeholder="如：<think>[\s\S]*?</think>"
                onChange={(e) => setRegexPattern(e.target.value)}
              />
            </div>
            <div className="flex flex-col gap-1">
              <FieldLabel htmlFor="regex-flags" hint="仅 i/m/s/u">
                标志位
              </FieldLabel>
              <Input
                id="regex-flags"
                value={regexFlags}
                placeholder="ims"
                onChange={(e) => setRegexFlags(e.target.value)}
              />
            </div>
          </div>

          <div className="flex flex-col gap-1">
            <FieldLabel htmlFor="regex-replacement">替换模板</FieldLabel>
            <Input
              id="regex-replacement"
              value={regexReplacement}
              placeholder="留空表示移除命中片段"
              onChange={(e) => setRegexReplacement(e.target.value)}
            />
          </div>

          <div className="flex flex-col gap-1">
            <FieldLabel htmlFor="regex-sample">测试样本文本</FieldLabel>
            <Textarea
              id="regex-sample"
              rows={3}
              value={regexSample}
              placeholder="粘贴待测试的对话输出或输入样例…"
              onChange={(e) => setRegexSample(e.target.value)}
            />
          </div>

          <div className="flex justify-end">
            <Button variant="amber" size="sm" loading={regexMutation.isPending} onClick={handleRunRegex}>
              运行正则测试
            </Button>
          </div>

          {regexResult ? (
            <div className="flex flex-col gap-2 rounded-xl border border-white/[0.08] bg-[#121216] p-3">
              {regexResult.timed_out ? (
                <div className="flex items-start gap-2 rounded-lg border border-red-400/35 bg-red-500/15 p-2.5 text-xs text-[var(--naro-danger)]">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>触发 0.2s 防 ReDoS 超时熔断，已安全中止执行并原样返回文本。</span>
                </div>
              ) : regexResult.error ? (
                <div className="flex items-start gap-2 rounded-lg border border-red-400/30 bg-red-500/10 p-2.5 text-xs text-[var(--naro-danger)]">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{regexResult.error}</span>
                </div>
              ) : null}

              <div className="flex flex-wrap items-center justify-between gap-2 text-xs tabular-nums">
                <Badge tone={regexResult.matched ? 'success' : 'outline'}>
                  {regexResult.matched ? `命中 ${regexResult.match_count} 次` : '未命中'}
                </Badge>
                <span className="text-[11px] text-[var(--naro-text-muted)]">
                  耗时 {regexResult.elapsed_ms.toFixed(2)} ms
                </span>
              </div>

              <div className="flex flex-col gap-1">
                <span className="text-[11px] text-[var(--naro-text-muted)]">替换输出结果</span>
                <pre className="m-0 overflow-x-auto whitespace-pre-wrap rounded-lg border border-white/[0.06] bg-black/40 p-2.5 font-mono text-xs text-[var(--naro-text)]">
                  {regexResult.output_text}
                </pre>
              </div>
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  )
}
