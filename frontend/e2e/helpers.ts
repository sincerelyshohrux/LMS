import { expect, type Page } from '@playwright/test'

export const PASSWORD = process.env.E2E_PASSWORD ?? 'demo-pass-2026'

/** Signs in through the login form, in Uzbek. */
export async function login(page: Page, identifier: string, password = PASSWORD): Promise<void> {
  await page.addInitScript(() => window.localStorage.setItem('lms.lang', 'uz'))
  await page.goto('/login')
  await page.getByLabel('Telefon raqami yoki foydalanuvchi nomi').fill(identifier)
  await page.getByLabel('Parol', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Kirish' }).click()
  await expect(page).not.toHaveURL(/\/login/)
}
