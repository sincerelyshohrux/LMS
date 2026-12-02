import { Component, lazy, Suspense, type ReactNode } from 'react'

import { cn, prefersReducedMotion } from '@/shared/lib/utils'

import type { CoreVariant } from './KnowledgeCore'

// three.js lives in its own chunk and loads only when a scene is on screen.
const KnowledgeCoreLazy = lazy(() => import('./KnowledgeCore'))

function supportsWebGL(): boolean {
  try {
    const canvas = document.createElement('canvas')
    return Boolean(canvas.getContext('webgl2') ?? canvas.getContext('webgl'))
  } catch {
    return false
  }
}

/** If WebGL fails (old device, disabled GPU) the page keeps working with the static artwork. */
class SceneBoundary extends Component<{ children: ReactNode; fallback: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children
  }
}

/** Static book silhouette with a soft glow: loading state, WebGL fallback. */
export function CoreSilhouette({ className }: { className?: string }) {
  return (
    <div aria-hidden className={cn('relative grid place-items-center', className)}>
      <div className="absolute size-2/3 rounded-full bg-[radial-gradient(circle,hsl(var(--primary)/0.35),transparent_65%)] blur-2xl" />
      <svg viewBox="0 0 120 100" className="relative w-1/2 max-w-56 opacity-80">
        {[-30, -18, -6, 6, 18, 30].map((a, i) => (
          <rect
            key={a}
            x="60"
            y="20"
            width="42"
            height="60"
            rx="2"
            transform={`rotate(${a} 60 50) skewY(-4)`}
            fill={i % 2 ? 'hsl(var(--accent) / 0.10)' : 'hsl(var(--primary) / 0.12)'}
            stroke={i % 2 ? 'hsl(var(--accent) / 0.7)' : 'hsl(var(--primary) / 0.8)'}
            strokeWidth="0.6"
          />
        ))}
        <circle cx="60" cy="50" r="4" fill="white" />
        <ellipse cx="60" cy="50" rx="54" ry="16" fill="none" stroke="hsl(var(--accent) / 0.6)" strokeWidth="0.5" />
      </svg>
    </div>
  )
}

export function KnowledgeCoreScene({ className, variant = 'accent' }: { className?: string; variant?: CoreVariant }) {
  const fallback = <CoreSilhouette className={className} />
  if (!supportsWebGL()) return fallback
  return (
    <SceneBoundary fallback={fallback}>
      <Suspense fallback={fallback}>
        <KnowledgeCoreLazy className={className} variant={variant} animate={!prefersReducedMotion()} />
      </Suspense>
    </SceneBoundary>
  )
}
