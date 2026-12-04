import { useState } from 'react'

/**
 * Runs `sync` during render on the first render and whenever one of `deps` changes
 * (compared with Object.is), so local state can be reset from props without an effect.
 * This is React's "adjusting state when a prop changes" pattern: the extra state updates
 * happen before the screen is painted, with no flash of stale values and no cascade of effects.
 * `sync` may only set this component's own state.
 */
export function useSyncOnChange(deps: readonly unknown[], sync: () => void): void {
  const [prev, setPrev] = useState<readonly unknown[] | null>(null)
  if (prev === null || prev.length !== deps.length || prev.some((v, i) => !Object.is(v, deps[i]))) {
    setPrev(deps)
    sync()
  }
}
