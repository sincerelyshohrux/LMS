import { useTranslation } from 'react-i18next'

import type { AttendanceStatus } from '@/shared/api/types'
import { cn } from '@/shared/lib/utils'

import { STATUS_CLASS, percentTone } from './status'

/** A compact one-letter cell for the history matrix and the student's recent marks. */
export function StatusChip({ status, className }: { status: AttendanceStatus | null; className?: string }) {
  const { t } = useTranslation()
  if (status === null) {
    return (
      <span className={cn('inline-flex size-7 items-center justify-center text-muted/60', className)} aria-label="—">
        ·
      </span>
    )
  }
  return (
    <span
      title={t(`attendance.statuses.${status}`)}
      className={cn(
        'inline-flex size-7 items-center justify-center rounded-lg border text-xs font-semibold',
        STATUS_CLASS[status],
        className,
      )}
    >
      {t(`attendance.short.${status}`)}
      <span className="sr-only">{t(`attendance.statuses.${status}`)}</span>
    </span>
  )
}

export function Percent({ value, className }: { value: number | null; className?: string }) {
  return (
    <span className={cn('font-semibold tabular', percentTone(value), className)}>
      {value === null ? '—' : `${Math.round(value)}%`}
    </span>
  )
}
