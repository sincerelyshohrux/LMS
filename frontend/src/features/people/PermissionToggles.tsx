import { Lock, TriangleAlert } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import type { Permission } from '@/shared/api/types'
import { cn } from '@/shared/lib/utils'
import { Badge, Switch } from '@/shared/ui/primitives'

export type ToggleState = Record<string, boolean>

/** Explains the three visual states once, so colour is never the only signal. */
export function PermissionLegend() {
  const { t } = useTranslation()
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
      <li className="flex items-center gap-1.5">
        <span className="size-2.5 rounded-full border border-border bg-surface-2" /> {t('perms.legendRole')}
      </li>
      <li className="flex items-center gap-1.5">
        <span className="size-2.5 rounded-full bg-success" /> {t('perms.legendGranted')}
      </li>
      <li className="flex items-center gap-1.5">
        <span className="size-2.5 rounded-full bg-danger" /> {t('perms.legendDenied')}
      </li>
      <li className="flex items-center gap-1.5">
        <TriangleAlert className="size-3.5 text-warning" /> {t('perms.dangerous')}
      </li>
    </ul>
  )
}

/**
 * Grouped permission switches. `base` is what the role template gives; with `showOverrides`
 * anything that differs from it is labelled as an explicit grant or denial. Controls the
 * viewer cannot change are disabled with a visible reason (anti-escalation is also enforced
 * by the backend).
 */
export function PermissionToggles({
  registry,
  base,
  value,
  onChange,
  lockReason,
  showOverrides = true,
}: {
  registry: Permission[]
  base: Set<string>
  value: ToggleState
  onChange: (code: string, enabled: boolean) => void
  /** Returns why a code cannot be changed, or null when it can. */
  lockReason: (code: string) => string | null
  showOverrides?: boolean
}) {
  const { t } = useTranslation()
  const groups = new Map<string, Permission[]>()
  for (const p of registry) groups.set(p.category, [...(groups.get(p.category) ?? []), p])

  return (
    <div className="grid gap-5">
      {[...groups.entries()].map(([category, perms]) => (
        <section key={category} className="grid gap-2">
          <h3 className="text-[13px] font-semibold text-muted">
            {t(`categories.${category}`, { defaultValue: category })}
          </h3>
          <div className="grid gap-1.5 xl:grid-cols-2">
            {perms.map((p) => {
              const enabled = value[p.code] ?? false
              const fromRole = base.has(p.code)
              const overridden = showOverrides && enabled !== fromRole
              const reason = lockReason(p.code)
              const descId = `perm-${p.code.replace('.', '-')}-desc`
              // Translated name by code; the registry description covers codes added later.
              const label = t(`permNames.${p.code}`, { defaultValue: p.description })
              return (
                <label
                  key={p.code}
                  className={cn(
                    'flex items-center justify-between gap-3 rounded-xl border px-3 py-2.5 transition-colors',
                    overridden
                      ? enabled
                        ? 'border-success/40 bg-success/8'
                        : 'border-danger/40 bg-danger/8'
                      : 'border-border/70 bg-surface-2/40',
                    reason ? 'cursor-not-allowed' : 'cursor-pointer hover:border-primary/40',
                  )}
                >
                  <span className="grid min-w-0 gap-0.5">
                    <span className="flex min-w-0 items-start gap-1.5 text-sm leading-snug">
                      {p.is_dangerous && (
                        <TriangleAlert
                          className="mt-0.5 size-3.5 shrink-0 text-warning"
                          aria-label={t('perms.dangerous')}
                        />
                      )}
                      <span className="min-w-0 break-words">{label}</span>
                    </span>
                    <span id={descId} className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted">
                      <code>{p.code}</code>
                      {overridden && (
                        <Badge tone={enabled ? 'success' : 'danger'} className="px-1.5 py-0 text-[10px]">
                          {enabled ? t('perms.granted') : t('perms.denied')}
                        </Badge>
                      )}
                      {reason && (
                        <span className="inline-flex items-center gap-1">
                          <Lock className="size-3" aria-hidden /> {reason}
                        </span>
                      )}
                    </span>
                  </span>
                  <Switch
                    checked={enabled}
                    disabled={reason !== null}
                    aria-label={label}
                    aria-describedby={descId}
                    onCheckedChange={(checked) => onChange(p.code, checked)}
                  />
                </label>
              )
            })}
          </div>
        </section>
      ))}
    </div>
  )
}
