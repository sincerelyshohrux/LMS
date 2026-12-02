import { motion, useMotionValue, useReducedMotion, useSpring, useTransform, type Variants } from 'motion/react'
import type { PointerEvent, ReactNode } from 'react'

import { cn } from '@/shared/lib/utils'

/** Fade/slide-in wrapper for page content. */
export function AnimatedPage({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: [0.2, 0.8, 0.2, 1] }}
      className={className}
    >
      {children}
    </motion.div>
  )
}

export const staggerParent: Variants = {
  hidden: {},
  show: { transition: { staggerChildren: 0.06 } },
}

export const staggerChild: Variants = {
  hidden: { opacity: 0, y: 16, scale: 0.98 },
  show: { opacity: 1, y: 0, scale: 1, transition: { duration: 0.4, ease: [0.2, 0.8, 0.2, 1] as const } },
}

/**
 * Card that tilts in 3D towards the pointer, with a moving highlight.
 * Disabled when the user prefers reduced motion.
 */
export function TiltCard({ children, className }: { children: ReactNode; className?: string }) {
  const reduce = useReducedMotion()
  const x = useMotionValue(0.5)
  const y = useMotionValue(0.5)
  const rotateX = useSpring(useTransform(y, [0, 1], [3, -3]), { stiffness: 200, damping: 18 })
  const rotateY = useSpring(useTransform(x, [0, 1], [-3, 3]), { stiffness: 200, damping: 18 })
  const glareX = useTransform(x, (v) => `${v * 100}%`)
  const glareY = useTransform(y, (v) => `${v * 100}%`)
  const glare = useTransform(
    [glareX, glareY],
    ([gx, gy]) => `radial-gradient(420px circle at ${gx} ${gy}, hsl(var(--primary) / 0.12), transparent 45%)`,
  )

  function onMove(e: PointerEvent<HTMLDivElement>) {
    if (e.pointerType !== 'mouse') return // tilt only for fine pointers
    const rect = e.currentTarget.getBoundingClientRect()
    x.set((e.clientX - rect.left) / rect.width)
    y.set((e.clientY - rect.top) / rect.height)
  }
  function onLeave() {
    x.set(0.5)
    y.set(0.5)
  }

  return (
    <motion.div
      variants={staggerChild}
      onPointerMove={reduce ? undefined : onMove}
      onPointerLeave={reduce ? undefined : onLeave}
      style={reduce ? undefined : { rotateX, rotateY, transformPerspective: 900 }}
      className={cn('relative overflow-hidden rounded-2xl', className)}
    >
      {!reduce && (
        <motion.div
          aria-hidden
          className="pointer-events-none absolute inset-0 z-10 opacity-60"
          style={{ background: glare }}
        />
      )}
      {/* Content stays flat so text and hit targets never move under the pointer. */}
      <div className="relative h-full">{children}</div>
    </motion.div>
  )
}
