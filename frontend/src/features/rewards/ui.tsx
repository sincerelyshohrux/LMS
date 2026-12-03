import { Coins, Gift } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import type { RedemptionStatus } from '@/shared/api/types'
import { cn } from '@/shared/lib/utils'
import { Badge } from '@/shared/ui/primitives'

/** "🪙 25": a coin amount with an optional sign for ledger rows. */
export function CoinAmount({
  value,
  signed = false,
  className,
}: {
  value: number
  signed?: boolean
  className?: string
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 font-semibold tabular',
        signed && value > 0 && 'text-success',
        signed && value < 0 && 'text-danger',
        className,
      )}
    >
      <Coins className="size-[1em] text-warning" aria-hidden />
      {signed && value > 0 ? `+${value}` : value}
    </span>
  )
}

const STATUS_TONE = {
  pending: 'warning',
  issued: 'success',
  rejected: 'danger',
  cancelled: 'neutral',
} as const

export function RedemptionStatusBadge({ status }: { status: RedemptionStatus }) {
  const { t } = useTranslation()
  return <Badge tone={STATUS_TONE[status]}>{t(`rewards.statuses.${status}`)}</Badge>
}

/** Prize picture, or a gift icon when there is none. */
export function RewardImage({ url, alt, className }: { url: string | null; alt: string; className?: string }) {
  return url ? (
    <img src={url} alt={alt} loading="lazy" className={cn('bg-surface-2 object-cover', className)} />
  ) : (
    <div className={cn('flex items-center justify-center bg-surface-2 text-muted', className)} aria-hidden>
      <Gift className="size-1/3 max-h-12 max-w-12" />
    </div>
  )
}
