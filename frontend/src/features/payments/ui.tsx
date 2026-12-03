import { useTranslation } from 'react-i18next'

import type { InvoiceStatus } from '@/shared/api/types'
import { Badge } from '@/shared/ui/primitives'

const TONE = { unpaid: 'danger', partial: 'warning', paid: 'success', cancelled: 'neutral' } as const

export function InvoiceStatusBadge({ status }: { status: InvoiceStatus }) {
  const { t } = useTranslation()
  return <Badge tone={TONE[status]}>{t(`payments.statuses.${status}`)}</Badge>
}

/** "Dekabr 2026" for a period such as "2026-12-01". */
export function PeriodLabel({ period }: { period: string }) {
  const { t } = useTranslation()
  const months = t('payments.months', { returnObjects: true }) as string[]
  const [y, m] = period.split('-')
  return (
    <span className="tabular">
      {months[Number(m) - 1] ?? m} {y}
    </span>
  )
}
