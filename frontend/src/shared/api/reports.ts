import { api } from './client'

export type ReportKind = 'payments' | 'debtors' | 'attendance' | 'grades'

function fileName(disposition: string | undefined, fallback: string): string {
  const utf = disposition?.match(/filename\*=UTF-8''([^;]+)/i)
  if (utf?.[1]) return decodeURIComponent(utf[1])
  const plain = disposition?.match(/filename="?([^";]+)"?/i)
  return plain?.[1] ?? fallback
}

/**
 * Downloads an Excel report. The file comes through the API client (in-memory token), so
 * the URL never carries credentials; a blob link then hands it to the browser.
 */
export async function downloadReport(kind: ReportKind, params: Record<string, string | undefined>): Promise<void> {
  // Error bodies of blob requests are not JSON, so the client cannot spot an expired token
  // there; a cheap JSON call first refreshes it when needed.
  await api.get('/me/notifications/unread-count')
  const response = await api.get<Blob>(`/reports/${kind}.xlsx`, {
    params: Object.fromEntries(Object.entries(params).filter(([, v]) => v)),
    responseType: 'blob',
  })
  const url = URL.createObjectURL(response.data)
  const link = document.createElement('a')
  link.href = url
  link.download = fileName(response.headers['content-disposition'] as string | undefined, `${kind}.xlsx`)
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
