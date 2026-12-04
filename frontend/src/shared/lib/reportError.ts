/**
 * Sends browser crashes to the API (`POST /client-errors`) so staff can see them on the
 * Activity page. Only the error text, a short stack and the path (no query string, no form
 * data, no tokens) leave the browser. Each distinct error is sent once per page load, and at
 * most 10 per load.
 */
const sent = new Set<string>()
const LIMIT = 10

export function reportError(error: unknown, kind?: string): void {
  try {
    const err = error instanceof Error ? error : new Error(typeof error === 'string' ? error : 'Unknown error')
    const name = kind ?? err.name ?? 'Error'
    const message = (err.message || 'Unknown error').slice(0, 500)
    const key = `${name}:${message}`
    if (sent.has(key) || sent.size >= LIMIT) return
    sent.add(key)
    const body = JSON.stringify({
      kind: name.slice(0, 120),
      message,
      stack: err.stack?.slice(0, 4000) ?? null,
      path: window.location.pathname.slice(0, 300),
      release: import.meta.env.MODE.slice(0, 40),
    })
    void fetch('/api/v1/client-errors', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body,
      keepalive: true,
      credentials: 'omit',
    }).catch(() => undefined)
  } catch {
    // Reporting must never throw.
  }
}

export function installErrorReporting(): void {
  window.addEventListener('error', (e) => reportError(e.error ?? e.message))
  window.addEventListener('unhandledrejection', (e) => {
    // API errors are shown to the user and logged by the server already.
    const reason: unknown = e.reason
    if (reason && typeof reason === 'object' && 'status' in reason) return
    reportError(reason, 'UnhandledRejection')
  })
}
