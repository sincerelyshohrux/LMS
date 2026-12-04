import { expect, test } from '@playwright/test'

test('anyone can check a certificate code without logging in', async ({ page }) => {
  await page.addInitScript(() => window.localStorage.setItem('lms.lang', 'uz'))
  await page.goto('/verify')
  await page.getByLabel('Tekshirish kodi').fill('IM-ZZZZ-ZZZZ')
  await page.getByRole('button', { name: 'Tekshirish' }).click()
  await expect(page).toHaveURL(/\/verify\/IM-ZZZZ-ZZZZ$/)
  await expect(page.getByText('Bunday kodli sertifikat topilmadi')).toBeVisible()
})
