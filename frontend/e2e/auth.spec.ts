import { expect, test } from '@playwright/test'

import { login } from './helpers'

test('a wrong password is refused', async ({ page }) => {
  await page.addInitScript(() => window.localStorage.setItem('lms.lang', 'uz'))
  await page.goto('/login')
  await page.getByLabel('Telefon raqami yoki foydalanuvchi nomi').fill('admin')
  await page.getByLabel('Parol', { exact: true }).fill('not-the-password')
  await page.getByRole('button', { name: 'Kirish' }).click()
  await expect(page.getByRole('alert').first()).toBeVisible()
  await expect(page).toHaveURL(/\/login/)
})

test('pages need a session', async ({ page }) => {
  await page.goto('/leads')
  await expect(page).toHaveURL(/\/login/)
})

test('the access token is never stored in the browser', async ({ page }) => {
  await login(page, 'admin')
  const stored = await page.evaluate(() => JSON.stringify({ ...localStorage, ...sessionStorage }))
  expect(stored).not.toMatch(/eyJ[\w-]+\.[\w-]+\./) // no JWT
  const cookies = await page.context().cookies()
  const refresh = cookies.find((c) => c.path.startsWith('/api/v1/auth'))
  expect(refresh?.httpOnly).toBe(true)
})
