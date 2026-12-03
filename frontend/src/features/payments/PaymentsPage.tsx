import { ChevronRight, FilePlus2, Wallet } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { useBranches } from '@/shared/api/queries'
import { useGenerateInvoices, useInvoices, useInvoiceSummary, type InvoiceFilters } from '@/shared/api/payments'
import type { InvoiceStatus } from '@/shared/api/types'
import { useAuth, useMe } from '@/shared/auth/AuthProvider'
import { DataState } from '@/shared/components/DataState'
import { AnimatedPage } from '@/shared/components/motion'
import { PageHeader } from '@/shared/components/PageHeader'
import { PAGE_SIZE, Pagination } from '@/shared/components/Pagination'
import { errorMessage } from '@/shared/i18n'
import { formatMoney, todayTashkent } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Card, Field, Input, Select, Skeleton, Table, Td, Th } from '@/shared/ui/primitives'

import { InvoiceDialog } from './InvoiceDialog'
import { ReminderCard } from './ReminderCard'
import { InvoiceStatusBadge, PeriodLabel } from './ui'

const STATUSES: InvoiceStatus[] = ['unpaid', 'partial', 'paid', 'cancelled']

function SummaryTile({ label, value, tone }: { label: string; value: string | undefined; tone?: string }) {
  return (
    <Card className="p-4">
      <p className="text-sm text-muted">{label}</p>
      {value === undefined ? (
        <Skeleton className="mt-1 h-7 w-28" />
      ) : (
        <p className={`font-display text-xl font-semibold tabular ${tone ?? ''}`}>{value}</p>
      )}
    </Card>
  )
}

export function PaymentsPage() {
  const { t } = useTranslation()
  const { can } = useAuth()
  const me = useMe()
  const branches = useBranches()
  const [month, setMonth] = useState(todayTashkent().slice(0, 7))
  const [status, setStatus] = useState<InvoiceStatus | ''>('')
  const [branchId, setBranchId] = useState('')
  const [offset, setOffset] = useState(0)
  const [openId, setOpenId] = useState<string | null>(null)
  const centreWide = me.data_scope === 'all'

  const base: InvoiceFilters = {
    period: month ? `${month}-01` : undefined,
    branch_id: centreWide && branchId ? branchId : undefined,
  }
  const invoices = useInvoices({ ...base, status: status || undefined }, offset, PAGE_SIZE)
  const summary = useInvoiceSummary(base)
  const generate = useGenerateInvoices()
  const s = summary.data
  const items = invoices.data?.items ?? []

  function reset<T>(setter: (v: T) => void) {
    return (v: T) => {
      setter(v)
      setOffset(0)
    }
  }

  return (
    <AnimatedPage className="grid gap-5">
      <PageHeader
        title={t('payments.title')}
        subtitle={t('payments.subtitle')}
        actions={
          can('invoice.manage') &&
          month && (
            <Button
              loading={generate.isPending}
              onClick={() =>
                generate.mutate(`${month}-01`, {
                  onSuccess: (r) => toast.success(t('payments.generated', { created: r.created, skipped: r.skipped })),
                  onError: (e) => toast.error(errorMessage(e)),
                })
              }
            >
              <FilePlus2 className="size-4" /> {t('payments.generate')}
            </Button>
          )
        }
      />

      <ReminderCard branchId={base.branch_id} />

      <Card className="flex flex-wrap items-end gap-3 p-4">
        <Field label={t('payments.month')} htmlFor="pay-month" className="w-44">
          <Input id="pay-month" type="month" value={month} onChange={(e) => reset(setMonth)(e.target.value)} />
        </Field>
        <Field label={t('payments.status')} htmlFor="pay-status" className="w-44">
          <Select
            id="pay-status"
            value={status}
            onChange={(e) => reset(setStatus)(e.target.value as InvoiceStatus | '')}
          >
            <option value="">{t('payments.allStatuses')}</option>
            {STATUSES.map((st) => (
              <option key={st} value={st}>
                {t(`payments.statuses.${st}`)}
              </option>
            ))}
          </Select>
        </Field>
        {centreWide && (branches.data?.length ?? 0) > 1 && (
          <Field label={t('kpi.branch')} htmlFor="pay-branch" className="w-48">
            <Select id="pay-branch" value={branchId} onChange={(e) => reset(setBranchId)(e.target.value)}>
              <option value="">{t('kpi.allBranches')}</option>
              {branches.data?.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </Select>
          </Field>
        )}
      </Card>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryTile label={t('payments.totalDue')} value={s && formatMoney(s.due)} />
        <SummaryTile label={t('payments.totalPaid')} value={s && formatMoney(s.paid)} tone="text-success" />
        <SummaryTile
          label={t('payments.outstanding')}
          value={s && formatMoney(s.outstanding)}
          tone={s && s.outstanding > 0 ? 'text-danger' : undefined}
        />
        <SummaryTile
          label={t('payments.counts')}
          value={s && t('payments.countsValue', { paid: s.fully_paid, total: s.invoices })}
        />
      </div>

      <DataState query={invoices} isEmpty={items.length === 0} emptyIcon={<Wallet />} emptyTitle={t('payments.empty')}>
        <Card className="overflow-hidden">
          <Table>
            <thead>
              <tr>
                <Th>{t('payments.student')}</Th>
                <Th>{t('payments.group')}</Th>
                <Th className="hidden md:table-cell">{t('payments.period')}</Th>
                <Th className="text-right">{t('payments.due')}</Th>
                <Th className="text-right">{t('payments.remaining')}</Th>
                <Th>{t('payments.status')}</Th>
                <Th className="w-8">
                  <span className="sr-only">{t('common.open')}</span>
                </Th>
              </tr>
            </thead>
            <tbody>
              {items.map((inv) => (
                <tr key={inv.id} className="cursor-pointer hover:bg-surface-2/40" onClick={() => setOpenId(inv.id)}>
                  <Td className="font-medium">
                    <button
                      type="button"
                      className="text-left focus-visible:underline focus-visible:outline-none"
                      onClick={(e) => {
                        e.stopPropagation()
                        setOpenId(inv.id)
                      }}
                    >
                      {inv.student.full_name}
                    </button>
                  </Td>
                  <Td>{inv.group.name}</Td>
                  <Td className="hidden md:table-cell">
                    <PeriodLabel period={inv.period} />
                  </Td>
                  <Td className="text-right tabular">{formatMoney(inv.due)}</Td>
                  <Td className={`text-right tabular ${inv.remaining > 0 ? 'font-semibold text-danger' : ''}`}>
                    {formatMoney(inv.remaining)}
                  </Td>
                  <Td>
                    <InvoiceStatusBadge status={inv.status} />
                  </Td>
                  <Td>
                    <ChevronRight className="size-4 text-muted" aria-hidden />
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>
        <Pagination offset={offset} total={invoices.data?.total ?? 0} onChange={setOffset} />
      </DataState>

      <InvoiceDialog invoiceId={openId} onClose={() => setOpenId(null)} />
    </AnimatedPage>
  )
}
