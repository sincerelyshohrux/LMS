import { Ban, Undo2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { useAddPayment, useCancelInvoice, useInvoice, useUpdateInvoice, useVoidPayment } from '@/shared/api/payments'
import type { InvoiceDetail, PaymentMethod, PaymentRow } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/AuthProvider'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { errorMessage } from '@/shared/i18n'
import { cn, formatDateTime, formatMoney } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Dialog } from '@/shared/ui/dialog'
import { Field, Input, Select } from '@/shared/ui/primitives'
import { PromptDialog } from '@/shared/ui/prompt-dialog'

import { InvoiceStatusBadge, PeriodLabel } from './ui'

const METHODS: PaymentMethod[] = ['cash', 'card', 'transfer']

function parseAmount(value: string): number | null {
  const digits = value.replace(/\s/g, '')
  return /^\d{1,9}$/.test(digits) ? Number(digits) : null
}

export function InvoiceDialog({ invoiceId, onClose }: { invoiceId: string | null; onClose: () => void }) {
  const { t } = useTranslation()
  const invoice = useInvoice(invoiceId)
  const data = invoice.data
  return (
    <Dialog
      open={Boolean(invoiceId)}
      onOpenChange={(o) => !o && onClose()}
      title={data ? data.student.full_name : t('payments.invoice')}
      description={
        data && (
          <>
            {data.group.name} · <PeriodLabel period={data.period} />
          </>
        )
      }
      size="lg"
    >
      <DataState query={invoice} isEmpty={false} skeleton={<RowsSkeleton rows={4} className="h-10" />}>
        {data && <InvoiceBody key={data.id} invoice={data} />}
      </DataState>
    </Dialog>
  )
}

function Row({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-3 py-1.5 text-sm">
      <dt className="text-muted">{label}</dt>
      <dd className={cn('tabular', strong && 'font-semibold')}>{value}</dd>
    </div>
  )
}

function InvoiceBody({ invoice }: { invoice: InvoiceDetail }) {
  const { t } = useTranslation()
  const { can } = useAuth()
  const [voiding, setVoiding] = useState<PaymentRow | null>(null)
  const [cancelling, setCancelling] = useState(false)
  const voidPayment = useVoidPayment()
  const cancel = useCancelInvoice(invoice.id)
  const open = invoice.status !== 'cancelled'

  return (
    <div className="grid gap-5">
      <div className="flex flex-wrap items-center gap-2">
        <InvoiceStatusBadge status={invoice.status} />
        {invoice.cancel_reason && <span className="text-sm text-muted">{invoice.cancel_reason}</span>}
      </div>
      <dl className="divide-y divide-border/60 rounded-xl border border-border px-4 py-1">
        <Row label={t('payments.amount')} value={formatMoney(invoice.amount)} />
        {invoice.discount > 0 && <Row label={t('payments.discount')} value={`− ${formatMoney(invoice.discount)}`} />}
        <Row label={t('payments.paid')} value={formatMoney(invoice.paid)} />
        <Row label={t('payments.remaining')} value={formatMoney(invoice.remaining)} strong />
      </dl>
      {invoice.note && <p className="text-sm text-muted">{invoice.note}</p>}

      {open && invoice.remaining > 0 && can('payment.create') && <PaymentForm invoice={invoice} />}
      {open && can('invoice.manage') && <DiscountForm invoice={invoice} />}

      <section className="grid gap-2" aria-labelledby="payments-title">
        <h3 id="payments-title" className="font-medium">
          {t('payments.history')}
        </h3>
        {invoice.payments.length === 0 ? (
          <p className="text-sm text-muted">{t('payments.noPayments')}</p>
        ) : (
          <ul className="divide-y divide-border/60">
            {invoice.payments.map((p) => (
              <li key={p.id} className={cn('flex items-start gap-3 py-2.5', p.voided_at && 'opacity-60')}>
                <div className="min-w-0 flex-1">
                  <p className={cn('font-medium tabular', p.voided_at && 'line-through')}>
                    {formatMoney(p.amount)}{' '}
                    <span className="text-sm font-normal text-muted">· {t(`payments.methods.${p.method}`)}</span>
                  </p>
                  <p className="text-xs text-muted">
                    {formatDateTime(p.paid_at)}
                    {p.received_by && ` · ${p.received_by.full_name}`}
                  </p>
                  {p.note && <p className="text-xs text-muted">{p.note}</p>}
                  {p.voided_at && (
                    <p className="text-xs text-danger">
                      {t('payments.voidedBy', { name: p.voided_by?.full_name ?? '—', reason: p.void_reason })}
                    </p>
                  )}
                </div>
                {!p.voided_at && can('payment.void') && (
                  <Button variant="ghost" size="sm" onClick={() => setVoiding(p)}>
                    <Undo2 className="size-4" /> {t('payments.void')}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      {open && invoice.paid === 0 && can('invoice.manage') && (
        <div className="flex justify-end">
          <Button variant="danger" size="sm" onClick={() => setCancelling(true)}>
            <Ban className="size-4" /> {t('payments.cancelInvoice')}
          </Button>
        </div>
      )}

      <PromptDialog
        open={Boolean(voiding)}
        onOpenChange={(o) => !o && setVoiding(null)}
        title={t('payments.voidTitle', { amount: voiding ? formatMoney(voiding.amount) : '' })}
        label={t('payments.reason')}
        maxLength={500}
        submitLabel={t('payments.void')}
        loading={voidPayment.isPending}
        onSubmit={(reason) =>
          voiding &&
          voidPayment.mutate(
            { paymentId: voiding.id, reason },
            {
              onSuccess: () => {
                toast.success(t('payments.voided'))
                setVoiding(null)
              },
              onError: (e) => toast.error(errorMessage(e)),
            },
          )
        }
      />
      <PromptDialog
        open={cancelling}
        onOpenChange={setCancelling}
        title={t('payments.cancelInvoice')}
        label={t('payments.reason')}
        maxLength={500}
        submitLabel={t('payments.cancelInvoice')}
        loading={cancel.isPending}
        onSubmit={(reason) =>
          cancel.mutate(reason, {
            onSuccess: () => {
              toast.success(t('payments.cancelled'))
              setCancelling(false)
            },
            onError: (e) => toast.error(errorMessage(e)),
          })
        }
      />
    </div>
  )
}

function PaymentForm({ invoice }: { invoice: InvoiceDetail }) {
  const { t } = useTranslation()
  const add = useAddPayment(invoice.id)
  const [amount, setAmount] = useState(String(invoice.remaining))
  const [method, setMethod] = useState<PaymentMethod>('cash')
  const [note, setNote] = useState('')
  const value = parseAmount(amount)
  const invalid = value === null || value <= 0 || value > invoice.remaining

  function submit(e: FormEvent) {
    e.preventDefault()
    if (invalid || value === null) return
    add.mutate(
      { amount: value, method, note: note.trim() || null },
      {
        onSuccess: (inv) => {
          toast.success(t('payments.received', { amount: formatMoney(value) }))
          setAmount(String(inv.remaining))
          setNote('')
        },
        onError: (err) => toast.error(errorMessage(err)),
      },
    )
  }

  return (
    <form onSubmit={submit} className="grid gap-3 rounded-xl border border-border bg-surface-2/30 p-4">
      <h3 className="font-medium">{t('payments.receive')}</h3>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field
          label={t('payments.amount')}
          htmlFor="pay-amount"
          error={amount && invalid ? t('payments.amountInvalid', { max: formatMoney(invoice.remaining) }) : undefined}
        >
          <Input
            id="pay-amount"
            inputMode="numeric"
            value={amount}
            aria-invalid={Boolean(amount) && invalid}
            onChange={(e) => setAmount(e.target.value)}
          />
        </Field>
        <Field label={t('payments.method')} htmlFor="pay-method">
          <Select id="pay-method" value={method} onChange={(e) => setMethod(e.target.value as PaymentMethod)}>
            {METHODS.map((m) => (
              <option key={m} value={m}>
                {t(`payments.methods.${m}`)}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <Field label={t('payments.note')} htmlFor="pay-note">
        <Input id="pay-note" value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} />
      </Field>
      <div className="flex justify-end">
        <Button type="submit" loading={add.isPending} disabled={invalid}>
          {t('payments.receive')}
        </Button>
      </div>
    </form>
  )
}

function DiscountForm({ invoice }: { invoice: InvoiceDetail }) {
  const { t } = useTranslation()
  const update = useUpdateInvoice(invoice.id)
  const [discount, setDiscount] = useState(invoice.discount ? String(invoice.discount) : '')
  const [note, setNote] = useState(invoice.note ?? '')
  const value = discount.trim() === '' ? 0 : parseAmount(discount)
  const invalid = value === null || value > invoice.amount
  const unchanged = value === invoice.discount && (note.trim() || null) === invoice.note

  function submit(e: FormEvent) {
    e.preventDefault()
    if (invalid || value === null) return
    update.mutate(
      { discount: value, note: note.trim() || null },
      {
        onSuccess: () => toast.success(t('payments.discountSaved')),
        onError: (err) => toast.error(errorMessage(err)),
      },
    )
  }

  return (
    <form onSubmit={submit} className="grid gap-3 sm:grid-cols-[10rem_1fr_auto] sm:items-end">
      <Field label={t('payments.discount')} htmlFor="inv-discount">
        <Input
          id="inv-discount"
          inputMode="numeric"
          placeholder="0"
          value={discount}
          aria-invalid={invalid}
          onChange={(e) => setDiscount(e.target.value)}
        />
      </Field>
      <Field label={t('payments.note')} htmlFor="inv-note">
        <Input id="inv-note" value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} />
      </Field>
      <Button type="submit" variant="secondary" loading={update.isPending} disabled={invalid || unchanged}>
        {t('common.save')}
      </Button>
    </form>
  )
}
