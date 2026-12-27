/**
 * SpikeAI 管理后台前端 UI 规范与视觉红线静态守卫（React 19 + Ant Design 5）。
 *
 * 铁律 1: 零裸原生 <button> - 所有交互按钮统一使用 Ant Design <Button>
 * 铁律 2: 零静态 style={{...}} 行内样式（存量棘轮只减不增，新文件上限 0）
 * 铁律 3: 零原生弹窗 - 严禁调用 window.alert / confirm / prompt
 */

import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)
const rootDir = path.resolve(__dirname, '..')
const repoRoot = path.resolve(rootDir, '..')

function loadInlineStyleBaseline() {
  const baselinePath = path.join(repoRoot, 'scripts', 'arch_ratchet_baseline.json')
  if (!fs.existsSync(baselinePath)) return {}
  try {
    const parsed = JSON.parse(fs.readFileSync(baselinePath, 'utf-8'))
    return parsed?.inline_styles ?? {}
  } catch (err) {
    console.error(`❌ 无法解析棘轮基线文件 ${baselinePath}:`, err)
    process.exit(1)
  }
}

const inlineStyleBaseline = loadInlineStyleBaseline()

function collectAdminTargets() {
  const found = []
  const srcRoot = path.resolve(rootDir, 'src')
  if (!fs.existsSync(srcRoot)) return found
  const walk = (dir) => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name)
      if (entry.isDirectory()) {
        if (entry.name === 'generated' || entry.name === '__tests__') continue
        walk(full)
      } else if (
        (entry.name.endsWith('.tsx') || entry.name.endsWith('.ts')) &&
        !entry.name.endsWith('.d.ts') &&
        !entry.name.endsWith('.test.ts') &&
        !entry.name.endsWith('.test.tsx') &&
        !entry.name.endsWith('.spec.ts') &&
        !entry.name.endsWith('.spec.tsx')
      ) {
        found.push(full)
      }
    }
  }
  walk(srcRoot)
  return found.sort()
}

function linesWithoutComments(content) {
  const stripped = content
    .replace(/\{\s*\/\*[\s\S]*?\*\/\s*\}/g, (block) => block.replace(/[^\n]/g, ' '))
    .replace(/\/\*[\s\S]*?\*\//g, (block) => block.replace(/[^\n]/g, ' '))
  return stripped.split('\n')
}

const targetArgs = process.argv.slice(2)
const filesToCheck = targetArgs.length > 0 ? targetArgs.map((f) => path.resolve(rootDir, f)) : collectAdminTargets()

console.log('===========================================================')
console.log('🔍 启动 SpikeAI 管理后台 UI 规范与视觉红线静态守卫检查...')
console.log('===========================================================')

let hasErrors = false

const rawButtonTagRegex = /<button\b[^>]*>/gs
const nativeDialogRegex = /(?:(?:\b(?:window|globalThis)\.)|(?<![.\w$]))(?:alert|confirm|prompt)\s*\(/
const staticAntdModalRegex = /\bModal\.(?:confirm|info|success|warning|error)\s*\(/

for (const filePath of filesToCheck) {
  const relPath = path.relative(rootDir, filePath).replace(/\\/g, '/')
  if (!fs.existsSync(filePath)) {
    console.warn(`⚠️ 文件不存在，跳过: ${relPath}`)
    continue
  }

  const content = fs.readFileSync(filePath, 'utf-8')
  const lines = linesWithoutComments(content)
  const strippedSource = lines.join('\n')
  let fileErrorCount = 0

  for (const match of strippedSource.matchAll(rawButtonTagRegex)) {
    const lineNo = strippedSource.slice(0, match.index ?? 0).split('\n').length
    console.error(`  ❌ [第 ${lineNo} 行 违规裸原生按钮]: ${match[0].replace(/\s+/g, ' ').trim()}`)
    console.error('     👉 铁律要求：管理后台严禁编写原生 <button>，请改用 Ant Design <Button>')
    fileErrorCount++
    hasErrors = true
  }

  lines.forEach((line, idx) => {
    const trimmed = line.trim()
    if (trimmed.startsWith('//') || trimmed.startsWith('*')) {
      return
    }
    if (nativeDialogRegex.test(line)) {
      console.error(`  ❌ [第 ${idx + 1} 行 违规原生弹窗]: ${trimmed}`)
      console.error('     👉 铁律要求：禁止调用 window.alert / confirm / prompt，请改用 Ant Design App.useApp()')
      fileErrorCount++
      hasErrors = true
    }
    if (staticAntdModalRegex.test(line)) {
      console.error(`  ❌ [第 ${idx + 1} 行 违规静态 Modal 调用]: ${trimmed}`)
      console.error('     👉 铁律要求：禁止调用静态 Modal.confirm/info/warning/error，请改用 App.useApp() 的 modal 实例')
      fileErrorCount++
      hasErrors = true
    }
  })

  const repoRelPath = `admin/${relPath}`
  const styleCap = Number(inlineStyleBaseline[repoRelPath] ?? 0)
  const staticStyleMatches = strippedSource.match(/(?<![A-Za-z0-9_$-])style\s*=\s*\{\{/g) ?? []
  if (staticStyleMatches.length > styleCap) {
    console.error(`  ❌ [行内样式棘轮超标]: 检测到 ${staticStyleMatches.length} 处静态 style={{（棘轮上限 ${styleCap}）`)
    console.error('     👉 铁律要求：请使用 Tailwind CSS v4 工具类与 --sa-* 语义变量替代静态 style={{')
    fileErrorCount++
    hasErrors = true
  }

  if (fileErrorCount > 0) {
    console.error(`\n📄 ${relPath}: ${fileErrorCount} 处违规`)
  }
}

console.log(`\n📊 已全量校验 ${filesToCheck.length} 个管理后台源码文件`)
console.log('===========================================================')
if (hasErrors) {
  console.error('❌ SpikeAI 管理后台 UI 规范检查失败！请按提示修复后再试。')
  console.log('===========================================================')
  process.exit(1)
}
console.log('🎉 SpikeAI 管理后台 UI 规范与视觉红线静态守卫检查全部通过！')
console.log('===========================================================')
