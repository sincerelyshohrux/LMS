import { SearchX, ShieldX } from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '@/shared/api/client'
import { errorMessage } from '@/shared/i18n'
import { Button } from '@/shared/ui/button'
import { EmptyState, ErrorState, Skeleton } from '@/shared/ui/primitives'

interface QueryLike {
  isLoading: boolean
  isError: boolean
  error: unknown
  refetch: () => unknown
}

export function RowsSkeleton({ rows = 6, className = 'h-12' }: { rows?: number; className?: string }) {
  return (
    <div className="grid gap-2 p-4" aria-busy>
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className={className} />
      ))}
    </div>
  )
}

/**
 * One place for the non-success states of a data surface: loading, error with retry,
 * forbidden, missing record, genuinely empty and filtered-empty (with a clear action).
 */
export function DataState({
  query,
  isEmpty,
  filtered = false,
  onClearFilters,
  emptyIcon,
  emptyTitle,
  skeleton,
  children,
}: {
  query: QueryLike
  isEmpty: boolean
  filtered?: boolean
  onClearFilters?: () => void
  emptyIcon?: ReactNode
  emptyTitle?: string
  skeleton?: ReactNode
  children: ReactNode
}) {
  const { t } = useTranslation()
  if (query.isLoading) return <>{skeleton ?? <RowsSkeleton />}</>
  if (query.isError) {
    const status = query.error instanceof ApiError ? query.error.status : 0
    if (status === 403) return <EmptyState icon={<ShieldX />} title={t('errors.PERMISSION_DENIED')} />
    if (status === 404) return <EmptyState icon={<SearchX />} title={t('common.notFound')} />
    return (
      <ErrorState
        title={`${t('common.loadError')}. ${errorMessage(query.error)}`}
        onRetry={() => void query.refetch()}
        retryLabel={t('common.retry')}
      />
    )
  }
  if (isEmpty) {
    if (filtered) {
      return (
        <EmptyState icon={<SearchX />} title={t('common.filteredEmpty')}>
          {onClearFilters && (
            <Button variant="secondary" size="sm" className="mt-1" onClick={onClearFilters}>
              {t('common.clearFilters')}
            </Button>
          )}
        </EmptyState>
      )
    }
    return <EmptyState icon={emptyIcon} title={emptyTitle ?? t('common.empty')} />
  }
  return <>{children}</>
}
