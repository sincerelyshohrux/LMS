import type { TFunction } from 'i18next'

import type { ScheduleSlot } from '@/shared/api/types'

export function weekdayShort(t: TFunction, weekday: number): string {
  const names = t('groups.weekdays', { returnObjects: true }) as string[]
  return names[weekday - 1] ?? String(weekday)
}

export function weekdayLong(t: TFunction, weekday: number): string {
  const names = t('groups.weekdaysLong', { returnObjects: true }) as string[]
  return names[weekday - 1] ?? String(weekday)
}

/** The API serialises times as "HH:MM:SS"; the UI shows and edits "HH:MM". */
export function hhmm(time: string): string {
  return time.slice(0, 5)
}

/** "Du, Ch, Ju · 14:00" when every slot starts at the same time, otherwise "Du 14:00, Ch 16:00". */
export function formatSchedule(t: TFunction, slots: ScheduleSlot[]): string {
  if (slots.length === 0) return t('groups.noSchedule')
  const times = new Set(slots.map((s) => hhmm(s.start_time)))
  if (times.size === 1) {
    return `${slots.map((s) => weekdayShort(t, s.weekday)).join(', ')} · ${hhmm(slots[0]?.start_time ?? '')}`
  }
  return slots.map((s) => `${weekdayShort(t, s.weekday)} ${hhmm(s.start_time)}`).join(', ')
}
