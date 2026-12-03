import type { AttendanceStatus } from '@/shared/api/types'

export const STATUSES: AttendanceStatus[] = ['present', 'late', 'absent', 'excused']

export const STATUS_CLASS: Record<AttendanceStatus, string> = {
  present: 'bg-success/15 text-success border-success/30',
  late: 'bg-warning/15 text-warning border-warning/30',
  absent: 'bg-danger/15 text-danger border-danger/30',
  excused: 'bg-accent/15 text-accent border-accent/30',
}

export function percentTone(percent: number | null): string {
  if (percent === null) return 'text-muted'
  if (percent >= 85) return 'text-success'
  if (percent >= 60) return 'text-warning'
  return 'text-danger'
}
