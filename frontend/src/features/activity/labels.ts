import type { TFunction } from 'i18next'

/** Human label for an audit action code; falls back to the raw code for unknown ones. */
export function actionLabel(t: TFunction, action: string): string {
  // Action codes contain dots, which i18next treats as nesting, so read the map as an object.
  const names = t('activity.actionNames', { returnObjects: true }) as Record<string, string>
  return names[action] ?? action
}

export function failureLabel(t: TFunction, reason: string | null): string {
  if (!reason) return ''
  return t(`activity.failureReasons.${reason}`, { defaultValue: reason })
}

/** Short device description from a user agent string, without any fingerprinting library. */
export function deviceLabel(ua: string | null): string {
  if (!ua) return '—'
  const browser = /Edg\//.test(ua)
    ? 'Edge'
    : /OPR\//.test(ua)
      ? 'Opera'
      : /Chrome\//.test(ua)
        ? 'Chrome'
        : /Firefox\//.test(ua)
          ? 'Firefox'
          : /Safari\//.test(ua)
            ? 'Safari'
            : null
  const os = /Android/.test(ua)
    ? 'Android'
    : /iPhone|iPad/.test(ua)
      ? 'iOS'
      : /Windows/.test(ua)
        ? 'Windows'
        : /Mac OS X/.test(ua)
          ? 'macOS'
          : /Linux/.test(ua)
            ? 'Linux'
            : null
  if (!browser && !os) return ua.slice(0, 40)
  return [browser, os].filter(Boolean).join(' · ')
}
