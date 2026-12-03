import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

import { ApiError } from '@/shared/api/client'

import { ru } from './ru'
import { uz } from './uz'

export const LANGUAGES = ['uz', 'ru'] as const
export type Language = (typeof LANGUAGES)[number]

// Only the UI language preference is stored in the browser (never tokens or user data).
const STORAGE_KEY = 'lms.lang'

function savedLanguage(): Language {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY)
    if (value && (LANGUAGES as readonly string[]).includes(value)) return value as Language
  } catch {
    // Storage blocked (private mode, policy): fall back to the default.
  }
  return 'uz'
}

i18n.on('languageChanged', (lng) => {
  document.documentElement.lang = lng
})

void i18n.use(initReactI18next).init({
  resources: { uz: { translation: uz }, ru: { translation: ru } },
  lng: savedLanguage(),
  fallbackLng: 'uz',
  supportedLngs: LANGUAGES,
  interpolation: { escapeValue: false }, // React already escapes
})

export function currentLanguage(): Language {
  return i18n.resolvedLanguage === 'ru' ? 'ru' : 'uz'
}

export function setLanguage(lng: Language): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, lng)
  } catch {
    // Not persisted; the choice still applies for this tab.
  }
  void i18n.changeLanguage(lng)
}

export default i18n

/** Map an API error code to a user-facing message in the current language. */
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
