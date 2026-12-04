import { expect, test } from '@playwright/test'

import { login } from './helpers'

test('a student sees the cabinet and their progress report', async ({ page }) => {
  await login(page, 'student')
  await expect(page).toHaveURL(/\/cabinet/)
  await expect(page.getByRole('heading', { name: /Salom/ })).toBeVisible()
  await page.getByRole('link', { name: /Mening o'zlashtirishim/ }).click()
  await expect(page.getByText("O'zlashtirish hisoboti")).toBeVisible()
  await expect(page.getByRole('button', { name: 'Chop etish' })).toBeVisible()
})

test('a student cannot open staff pages', async ({ page }) => {
  await login(page, 'student')
  await page.goto('/leads')
  await expect(page).toHaveURL(/\/cabinet/)
})
