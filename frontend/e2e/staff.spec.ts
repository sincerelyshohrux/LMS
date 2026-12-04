import { expect, test } from '@playwright/test'

import { login } from './helpers'

test('an administrator adds a lead and moves it along', async ({ page }) => {
  await login(page, 'admin')
  await page.getByRole('link', { name: 'Arizalar' }).first().click()
  await expect(page.getByRole('heading', { name: 'Arizalar' })).toBeVisible()

  const phone = `+99890${Math.floor(1_000_000 + Math.random() * 8_999_999)}`
  const name = `E2E Sinov ${phone.slice(-4)}`
  await page.getByRole('button', { name: 'Yangi ariza' }).click()
  const form = page.getByRole('dialog', { name: 'Yangi ariza' })
  await form.getByLabel('Ism familiya').fill(name)
  await form.getByLabel('Telefon').fill(phone)
  await form.getByRole('button', { name: 'Saqlash' }).click()

  const dialog = page.getByRole('dialog', { name })
  await expect(dialog).toBeVisible()
  await expect(dialog.getByText("Ariza qo'shildi")).toBeVisible()
  await dialog.getByRole('button', { name: "Bog'lanildi" }).click()
  await expect(dialog.getByText("Yangi → Bog'lanildi")).toBeVisible()

  // Tidy up: a finished test lead should not stay open.
  await dialog.getByRole('button', { name: "Yo'qotildi" }).click()
  await page.getByLabel('Sababi').fill('E2E test')
  await page.getByRole('button', { name: 'Saqlash' }).click()
  await expect(dialog.getByText("Bog'lanildi → Yo'qotildi")).toBeVisible()
})

test('staff open the main pages without errors', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await login(page, 'admin')
  for (const [path, heading] of [
    ['/', null],
    ['/students', "O'quvchilar"],
    ['/groups', 'Guruhlar'],
    ['/courses', 'Kurslar'],
    ['/schedule', null],
    ['/leads', 'Arizalar'],
  ] as const) {
    await page.goto(path)
    if (heading) await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible()
    await expect(page.getByRole('main')).toBeVisible()
  }
  expect(errors).toEqual([])
})

test('a teacher does not see leads', async ({ page }) => {
  await login(page, 'teacher')
  await expect(page.getByRole('link', { name: 'Guruhlar' }).first()).toBeVisible()
  await expect(page.getByRole('link', { name: 'Arizalar' })).toHaveCount(0)
})
