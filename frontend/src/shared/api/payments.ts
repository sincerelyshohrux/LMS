import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from './client'
import type {
  DebtorsSummary,
  Invoice,
  InvoiceDetail,
  InvoiceStatus,
  InvoiceSummary,
  MyBilling,
  Page,
  PaymentMethod,
  ReminderSettings,
} from './types'

export interface InvoiceFilters {
  period?: string
  status?: InvoiceStatus
  branch_id?: string
  group_id?: string
  student_id?: string
}

function clean(f: object) {
  return Object.fromEntries(Object.entries(f).filter(([, v]) => v !== undefined && v !== ''))
}

export function useInvoices(filters: InvoiceFilters, offset: number, limit: number) {
  return useQuery({
    queryKey: ['invoices', 'list', filters, offset, limit],
    queryFn: async () =>
      (await api.get<Page<Invoice>>('/invoices', { params: clean({ ...filters, offset, limit }) })).data,
    placeholderData: keepPreviousData,
  })
}

export function useInvoiceSummary(filters: InvoiceFilters) {
  return useQuery({
    queryKey: ['invoices', 'summary', filters],
    queryFn: async () => (await api.get<InvoiceSummary>('/invoices/summary', { params: clean(filters) })).data,
    placeholderData: keepPreviousData,
  })
}

export function useInvoice(id: string | null) {
  return useQuery({
    queryKey: ['invoices', 'detail', id],
    queryFn: async () => (await api.get<InvoiceDetail>(`/invoices/${id}`)).data,
    enabled: Boolean(id),
  })
}

function useOnInvoiceChange() {
  const qc = useQueryClient()
  return (invoice?: InvoiceDetail) => {
    if (invoice) qc.setQueryData(['invoices', 'detail', invoice.id], invoice)
    void qc.invalidateQueries({ queryKey: ['invoices', 'list'] })
    void qc.invalidateQueries({ queryKey: ['invoices', 'summary'] })
  }
}

export function useGenerateInvoices() {
  const changed = useOnInvoiceChange()
  return useMutation({
    mutationFn: async (period: string) =>
      (await api.post<{ period: string; created: number; skipped: number }>('/invoices/generate', { period })).data,
    onSuccess: () => changed(),
  })
}

export function useAddPayment(invoiceId: string) {
  const changed = useOnInvoiceChange()
  return useMutation({
    mutationFn: async (input: { amount: number; method: PaymentMethod; note: string | null }) =>
      (await api.post<InvoiceDetail>(`/invoices/${invoiceId}/payments`, input)).data,
    onSuccess: changed,
  })
}

export function useUpdateInvoice(invoiceId: string) {
  const changed = useOnInvoiceChange()
  return useMutation({
    mutationFn: async (input: { discount?: number; note?: string | null }) =>
      (await api.patch<InvoiceDetail>(`/invoices/${invoiceId}`, input)).data,
    onSuccess: changed,
  })
}

export function useCancelInvoice(invoiceId: string) {
  const changed = useOnInvoiceChange()
  return useMutation({
    mutationFn: async (reason: string) =>
      (await api.post<InvoiceDetail>(`/invoices/${invoiceId}/cancel`, { reason })).data,
    onSuccess: changed,
  })
}

export function useVoidPayment() {
  const changed = useOnInvoiceChange()
  return useMutation({
    mutationFn: async ({ paymentId, reason }: { paymentId: string; reason: string }) =>
      (await api.post<InvoiceDetail>(`/payments/${paymentId}/void`, { reason })).data,
    onSuccess: changed,
  })
}

export function useMyBilling() {
  return useQuery({
    queryKey: ['billing', 'me'],
    queryFn: async () => (await api.get<MyBilling>('/me/billing')).data,
  })
}

export function useDebtors(branchId: string | undefined, enabled: boolean) {
  return useQuery({
    queryKey: ['invoices', 'debtors', branchId],
    queryFn: async () =>
      (await api.get<DebtorsSummary>('/invoices/debtors', { params: clean({ branch_id: branchId, limit: 5 }) })).data,
    placeholderData: keepPreviousData,
    enabled,
  })
}

export function useReminderSettings(enabled: boolean) {
  return useQuery({
    queryKey: ['invoices', 'reminders'],
    queryFn: async () => (await api.get<ReminderSettings>('/invoices/reminders')).data,
    enabled,
  })
}

export function useSetReminderSettings() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (data: ReminderSettings) => (await api.put<ReminderSettings>('/invoices/reminders', data)).data,
    onSuccess: (data) => qc.setQueryData(['invoices', 'reminders'], data),
  })
}

export function useRemindDebtors() {
  return useMutation({
    mutationFn: async (branchId: string | undefined) =>
      (await api.post<{ students: number }>('/invoices/remind', null, { params: clean({ branch_id: branchId }) })).data,
  })
}
