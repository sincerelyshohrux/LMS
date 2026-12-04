import { Bug, Monitor, Server } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { useSystemErrors } from '@/shared/api/growth'
import { DataState } from '@/shared/components/DataState'
import { formatDateTime, formatRelative } from '@/shared/lib/utils'
import { Badge, Card } from '@/shared/ui/primitives'

/** Recent server crashes and browser errors (kept for the last 300). */
export function ErrorsTab() {
  const { t } = useTranslation()
  const errors = useSystemErrors(true)
  return (
    <Card>
      <p className="border-b border-border/70 px-4 py-3 text-sm text-muted">{t('monitoring.hint')}</p>
      <DataState
        query={errors}
        isEmpty={(errors.data?.length ?? 0) === 0}
        emptyIcon={<Bug />}
        emptyTitle={t('monitoring.empty')}
      >
        <ul className="divide-y divide-border/60">
          {errors.data?.map((e, i) => (
            <li key={`${e.at}-${i}`} className="grid gap-1 px-4 py-3">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone={e.source === 'server' ? 'danger' : 'warning'}>
                  {e.source === 'server' ? <Server className="size-3" /> : <Monitor className="size-3" />}
                  {t(`monitoring.source.${e.source}`)}
                </Badge>
                <span className="font-mono text-sm font-medium">{e.kind}</span>
                <span className="text-xs text-muted" title={formatDateTime(e.at)}>
                  {formatRelative(e.at)}
                </span>
              </div>
              <p className="text-sm break-words">{e.message}</p>
              <p className="font-mono text-xs break-all text-muted">
                {[e.method, e.path].filter(Boolean).join(' ')}
                {e.request_id && ` · request ${e.request_id}`}
              </p>
              {e.stack && (
                <details>
                  <summary className="cursor-pointer text-xs text-muted hover:text-text">
                    {t('monitoring.stack')}
                  </summary>
                  <pre className="mt-1 max-h-60 overflow-auto rounded-lg bg-surface-2/60 p-2 text-[11px] whitespace-pre-wrap">
                    {e.stack}
                  </pre>
                </details>
              )}
            </li>
          ))}
        </ul>
      </DataState>
    </Card>
  )
}
