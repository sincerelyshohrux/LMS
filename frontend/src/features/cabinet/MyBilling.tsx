import { Wallet } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { InvoiceStatusBadge, PeriodLabel } from '@/features/payments/ui'
import { useMyBilling } from '@/shared/api/payments'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { formatDateTime, formatMoney } from '@/shared/lib/utils'
import { Card } from '@/shared/ui/primitives'

/** The student's monthly invoices and what is still to pay. */
export function MyBilling() {
  const { t } = useTranslation()
  const billing = useMyBilling()
  const data = billing.data

  return (
    <section aria-labelledby="billing-title" className="grid gap-3">
      <div className="flex items-baseline justify-between gap-3">
        <h2 id="billing-title" className="font-display text-xl font-semibold">
          {t('payments.myTitle')}
        </h2>
        {data && data.outstanding > 0 && (
          <span className="text-sm font-semibold text-danger tabular">
            {t('payments.myDebt', { amount: formatMoney(data.outstanding) })}
          </span>
        )}
      </div>
      <DataState
        query={billing}
        isEmpty={(data?.invoices.length ?? 0) === 0}
        emptyIcon={<Wallet />}
        emptyTitle={t('payments.myEmpty')}
        skeleton={<RowsSkeleton rows={1} className="h-20" />}
      >
        <ul className="grid gap-3">
          {data?.invoices.slice(0, 6).map((inv) => (
            <li key={inv.id}>
              <Card className="grid gap-2 p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="font-medium">
                      <PeriodLabel period={inv.period} />
                    </p>
                    <p className="truncate text-xs text-muted">{inv.group.name}</p>
                  </div>
                  <InvoiceStatusBadge status={inv.status} />
                </div>
                <p className="text-sm tabular">
                  {t('payments.myLine', {
                    paid: formatMoney(inv.paid),
                    due: formatMoney(inv.due),
                  })}
                </p>
                {inv.payments.length > 0 && (
                  <ul className="text-xs text-muted">
                    {inv.payments.map((p) => (
                      <li key={p.id} className="tabular">
                        {formatDateTime(p.paid_at)} · {formatMoney(p.amount)} · {t(`payments.methods.${p.method}`)}
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </li>
          ))}
        </ul>
      </DataState>
    </section>
  )
}
