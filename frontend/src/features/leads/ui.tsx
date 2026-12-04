import { useTranslation } from 'react-i18next'

import type { LeadStatus } from '@/shared/api/types'
import { Badge } from '@/shared/ui/primitives'

const TONE = {
  new: 'primary',
  contacted: 'accent',
  trial: 'warning',
  enrolled: 'success',
  lost: 'neutral',
} as const

export function LeadStatusBadge({ status }: { status: LeadStatus }) {
  const { t } = useTranslation()
  return <Badge tone={TONE[status]}>{t(`leads.status.${status}`)}</Badge>
}
