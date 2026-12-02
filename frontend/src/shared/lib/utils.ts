import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs))
}

const TZ = 'Asia/Tashkent'

const dateTimeFmt = new Intl.DateTimeFormat('uz-UZ', {
  timeZone: TZ,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
})

/** All timestamps come from the API in UTC and are displayed in Tashkent time. */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  return dateTimeFmt.format(new Date(iso))
}

/**
 * Uzbek relative time ("5 daqiqa oldin"). Built by hand because browsers ship incomplete
 * `uz` data for Intl.RelativeTimeFormat (it renders "-16 s").
 */
export function formatRelative(iso: string | null | undefined): string {
  if (!iso) return '—'
  const sec = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000))
  if (sec < 45) return 'hozirgina'
  if (sec < 3600) return `${Math.max(1, Math.round(sec / 60))} daqiqa oldin`
  if (sec < 86400) return `${Math.round(sec / 3600)} soat oldin`
  if (sec < 86400 * 30) return `${Math.round(sec / 86400)} kun oldin`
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
