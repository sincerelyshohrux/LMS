import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

import { ApiError } from '@/shared/api/client'

import { uz } from './uz'

void i18n.use(initReactI18next).init({
  resources: { uz: { translation: uz } },
  lng: 'uz',
  fallbackLng: 'uz',
  interpolation: { escapeValue: false }, // React already escapes
})

export default i18n

/** Map an API error code to a user-facing Uzbek message. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'ACCOUNT_LOCKED') {
      const seconds = Number(error.details.retry_after ?? 900)
      return i18n.t('errors.ACCOUNT_LOCKED', { minutes: Math.max(1, Math.ceil(seconds / 60)) })
    }
    if (error.code === 'PASSWORD_TOO_WEAK') {
      const problems = (error.details.problems as string[] | undefined) ?? []
      const parts = problems.map((p) => i18n.t(`passwordProblems.${p}`, { defaultValue: p }))
      return `${i18n.t('errors.PASSWORD_TOO_WEAK')}: ${parts.join(', ')}`
    }
    const key = `errors.${error.code}`
    return i18n.exists(key) ? i18n.t(key) : i18n.t('errors.UNKNOWN')
  }
  return i18n.t('errors.UNKNOWN')
}
