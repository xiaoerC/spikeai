import fs from 'node:fs'
import { chromium, defineConfig } from '@playwright/test'

function resolveFallbackExecutable(): string | undefined {
  if (process.env.CI) return undefined
  try {
    if (fs.existsSync(chromium.executablePath())) return undefined
  } catch {
    // 忽略探测异常并尝试本机已安装浏览器
  }
  const candidates = [
    process.env.PLAYWRIGHT_EXECUTABLE_PATH,
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  ].filter((p): p is string => Boolean(p))
  return candidates.find((p) => fs.existsSync(p))
}

const executablePath = resolveFallbackExecutable()

export default defineConfig({
  testDir: './tests/e2e',
  timeout: 45_000,
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://127.0.0.1:5173',
    viewport: { width: 1440, height: 900 },
    trace: 'retain-on-failure',
    launchOptions: executablePath ? { executablePath } : undefined,
  },
})
