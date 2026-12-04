import { TriangleAlert } from 'lucide-react'
import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { isRouteErrorResponse, Link, useRouteError } from 'react-router'

import { reportError } from '@/shared/lib/reportError'
import { Button } from '@/shared/ui/button'

/** Shown instead of React Router's developer error screen when a page crashes. */
export function RouteError() {
  const { t } = useTranslation()
  const error = useRouteError()
  useEffect(() => {
    // 404s from the router are not crashes; chunk-load and render errors are.
    if (!isRouteErrorResponse(error)) reportError(error)
  }, [error])
  return (
    <div role="alert" className="grid min-h-dvh place-items-center p-6 text-center">
      <div className="grid max-w-sm justify-items-center gap-4">
        <div className="rounded-2xl bg-danger/15 p-4 text-danger">
          <TriangleAlert className="size-7" />
        </div>
        <h1 className="font-display text-xl font-semibold">{t('errors.UNKNOWN')}</h1>
        <div className="flex gap-2">
          <Button onClick={() => window.location.reload()}>{t('common.retry')}</Button>
          <Button asChild variant="ghost">
            <Link to="/">{t('nav.dashboard')}</Link>
          </Button>
        </div>
      </div>
    </div>
  )
}
