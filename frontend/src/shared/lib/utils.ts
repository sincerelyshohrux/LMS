import { clsx, type ClassValue } from 'clsx'
import i18n from 'i18next'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs))
}

const TZ = 'Asia/Tashkent'

const dateTimeFormats = new Map<string, Intl.DateTimeFormat>()

function dateTimeFmt(): Intl.DateTimeFormat {
  const locale = i18n.resolvedLanguage === 'ru' ? 'ru-RU' : 'uz-UZ'
  let fmt = dateTimeFormats.get(locale)
  if (!fmt) {
    fmt = new Intl.DateTimeFormat(locale, {
      timeZone: TZ,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    })
    dateTimeFormats.set(locale, fmt)
  }
  return fmt
}

/** All timestamps come from the API in UTC and are displayed in Tashkent time. */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  return dateTimeFmt().format(new Date(iso))
}

/**
 * Relative time ("5 daqiqa oldin", "5 минут назад") from the i18n `time.*` keys. Built by
 * hand because browsers ship incomplete `uz` data for Intl.RelativeTimeFormat ("-16 s").
 */
export function formatRelative(iso: string | null | undefined): string {
  if (!iso) return '—'
  const sec = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000))
  if (sec < 45) return i18n.t('time.justNow')
  if (sec < 3600) return i18n.t('time.minutesAgo', { count: Math.max(1, Math.round(sec / 60)) })
  if (sec < 86400) return i18n.t('time.hoursAgo', { count: Math.round(sec / 3600) })
  if (sec < 86400 * 30) return i18n.t('time.daysAgo', { count: Math.round(sec / 86400) })
  return formatDateTime(iso)
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() ?? '')
    .join('')
}

export function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

/** A calendar date ("2026-11-02") shown as dd.mm.yyyy; no timezone shift for DATE values. */
export function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  const [y, m, d] = value.slice(0, 10).split('-')
  return y && m && d ? `${d}.${m}.${y}` : value
}

/** Today's calendar date in Tashkent as yyyy-mm-dd. */
export function todayTashkent(): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: TZ }).format(new Date())
}

/** "1.4 MB", "820 KB": binary units with short Latin labels in every language. */
export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  const units = ['KB', 'MB', 'GB']
  let value = bytes / 1024
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit += 1
  }
  const shown = value >= 10 ? Math.round(value) : Number(value.toFixed(1))
  return `${shown} ${units[unit]}`
}

/** "1 250 000 so'm" / "1 250 000 сум": whole so'm with space-grouped thousands. */
export function formatMoney(amount: number): string {
  return `${String(Math.round(amount)).replace(/\B(?=(\d{3})+(?!\d))/g, ' ')} ${i18n.t('common.currency')}`
}
