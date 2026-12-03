import { hhmm } from '@/features/groups/schedule'
import type { ScheduleSlot } from '@/shared/api/types'

export interface WeekEntry {
  key: string
  weekday: number
  start: string // HH:MM
  end: string // HH:MM
  title: string
  subtitle: string
  teacher?: string
  room: string | null
  link: string
  clash?: boolean
}

export function endTime(start: string, minutes: number): string {
  const [h = 0, m = 0] = hhmm(start).split(':').map(Number)
  const total = Math.min(h * 60 + m + minutes, 24 * 60 - 1)
  return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}

export function slotEntries(
  slots: ScheduleSlot[],
  base: Omit<WeekEntry, 'key' | 'weekday' | 'start' | 'end'>,
  keyPrefix: string,
): WeekEntry[] {
  return slots.map((s) => ({
    ...base,
    key: `${keyPrefix}-${s.weekday}-${s.start_time}`,
    weekday: s.weekday,
    start: hhmm(s.start_time),
    end: endTime(s.start_time, s.duration_minutes),
  }))
}
