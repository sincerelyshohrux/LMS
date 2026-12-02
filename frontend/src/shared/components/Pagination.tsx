import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/shared/ui/button'

export const PAGE_SIZE = 20

export function Pagination({
  offset,
  total,
  onChange,
  limit = PAGE_SIZE,
}: {
  offset: number
  total: number
  onChange: (offset: number) => void
  limit?: number
}) {
  const { t } = useTranslation()
  if (total === 0) return null
  if (total <= limit) return <p className="px-4 py-3 text-xs text-muted">{t('common.total', { count: total })}</p>
  const page = Math.floor(offset / limit) + 1
  const pages = Math.ceil(total / limit)
  return (
    <div className="flex items-center justify-between gap-2 px-4 py-3 text-xs text-muted">
      <span>{t('common.total', { count: total })}</span>
      <div className="flex items-center gap-2">
        <Button
          variant="ghost"
          size="icon"
          disabled={offset === 0}
          onClick={() => onChange(Math.max(0, offset - limit))}
          aria-label={t('common.prev')}
        >
          <ChevronLeft />
        </Button>
        <span>
          {page} / {pages}
        </span>
        <Button
          variant="ghost"
          size="icon"
          disabled={page >= pages}
          onClick={() => onChange(offset + limit)}
          aria-label={t('common.next')}
        >
          <ChevronRight />
        </Button>
      </div>
    </div>
  )
}
