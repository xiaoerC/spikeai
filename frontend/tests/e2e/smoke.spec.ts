import { expect, test } from '@playwright/test'

const VIEWPORTS = [
  { name: 'mobile-390x844', width: 390, height: 844, expectMobileNav: true },
  { name: 'tablet-768x1024', width: 768, height: 1024, expectMobileNav: false },
  { name: 'desktop-1440x900', width: 1440, height: 900, expectMobileNav: false },
] as const

test.describe('叙梦 Naro C 端三视口零横向溢出冒烟测试', () => {
  for (const vp of VIEWPORTS) {
    test(`${vp.name}: 零横向溢出、正确壳层呈现与零未捕获运行异常`, async ({ page }) => {
      const pageErrors: string[] = []
      page.on('pageerror', (err) => {
        pageErrors.push(err.message)
      })

      await page.setViewportSize({ width: vp.width, height: vp.height })
      await page.goto('/')

      await expect(page.getByRole('heading', { name: /叙梦 Naro/ })).toBeVisible()

      const hasHorizontalOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
      )
      expect(hasHorizontalOverflow).toBe(false)

      if (vp.expectMobileNav) {
        await expect(page.getByRole('navigation', { name: '移动端底部导航' })).toBeVisible()
      } else {
        await expect(page.getByRole('complementary', { name: '主导航侧边栏' })).toBeVisible()
      }

      expect(pageErrors).toEqual([])
    })
  }
})
