import { useTranslation } from 'react-i18next'

import type { GroupStatus, MembershipStatus } from '@/shared/api/types'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/primitives'

const GROUP_TONE = {
  planned: 'accent',
  active: 'success',
  finished: 'neutral',
  archived: 'neutral',
} as const
const MEMBER_TONE = {
  active: 'success',
  frozen: 'warning',
  left: 'neutral',
} as const

export function GroupStatusBadge({ status }: { status: GroupStatus }) {
  const { t } = useTranslation()
  return <Badge tone={GROUP_TONE[status]}>{t(`groups.statuses.${status}`)}</Badge>
}

export function MemberStatusBadge({ status }: { status: MembershipStatus }) {
  const { t } = useTranslation()
  return <Badge tone={MEMBER_TONE[status]}>{t(`groups.memberStatuses.${status}`)}</Badge>
}

/** Accessible progress bar with a visible text label. */
export function ProgressBar({
  value,
  max,
  label,
  className,
  tone = 'primary',
}: {
  value: number
  max: number
  label: string
  className?: string
  tone?: 'primary' | 'success'
}) {
  const percent = max > 0 ? Math.min(100, Math.round((value / max) * 100)) : 0
  return (
    <div className={cn('grid gap-1.5', className)}>
      <div className="flex justify-between text-xs text-muted tabular">
        <span>{label}</span>
        <span>{percent}%</span>
      </div>
      <div
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={max}
        aria-valuenow={value}
        aria-label={label}
        className="h-2 overflow-hidden rounded-full bg-surface-2"
      >
        <div
          className={cn(
            'h-full rounded-full transition-[width] duration-500',
            tone === 'success' ? 'bg-success' : 'bg-gradient-to-r from-primary to-accent',
          )}
          style={{ width: `${percent}%` }}
        />
      </div>
    </div>
  )
}
