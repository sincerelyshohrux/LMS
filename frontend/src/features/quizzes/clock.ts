import { useEffect, useState } from 'react'

export function windowState(opensAt: string | null, closesAt: string): { upcoming: boolean; closed: boolean } {
  const now = Date.now()
  return {
    upcoming: opensAt !== null && new Date(opensAt).getTime() > now,
    closed: new Date(closesAt).getTime() < now,
  }
}

/** "m:ss" (or "h:mm:ss") for a number of milliseconds. */
export function formatClock(ms: number): string {
  const total = Math.max(0, Math.ceil(ms / 1000))
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  const mm = String(m).padStart(h ? 2 : 1, '0')
  return `${h ? `${h}:` : ''}${mm}:${String(s).padStart(2, '0')}`
}

/** Re-renders every second; returns Date.now() corrected by the server clock offset. */
export function useServerNow(offsetMs: number): number {
  const [now, setNow] = useState(() => Date.now() + offsetMs)
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now() + offsetMs), 1000)
    return () => window.clearInterval(id)
  }, [offsetMs])
  return now
}
