import { Edges, Float, RoundedBox, Sparkles } from '@react-three/drei'
import { Canvas, useFrame } from '@react-three/fiber'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import type { Group } from 'three'

/**
 * The Ilm Markaz motif: translucent sheets fanning open like the pages of a book, a small
 * luminous center and two fine orbital rings. One scene, two sizes (login hero, dashboard
 * accent). Decorative only: hidden from assistive tech and keyboard navigation.
 */

export type CoreVariant = 'hero' | 'accent'

const PAGE_COUNT = 7

function Pages({ spread }: { spread: number }) {
  return (
    <group>
      {Array.from({ length: PAGE_COUNT }, (_, i) => {
        // Fan the sheets around the spine (the y axis at x = 0), like an opening book.
        const t = i / (PAGE_COUNT - 1) - 0.5
        const angle = t * spread
        const tint = i % 2 === 0 ? '#c9bcff' : '#a9e8f4'
        return (
          <group key={i} rotation={[0, angle, 0]}>
            <RoundedBox args={[1.3, 1.75, 0.03]} radius={0.012} smoothness={2} position={[0.66, 0, 0]}>
              <meshPhysicalMaterial
                color={tint}
                roughness={0.45}
                metalness={0.05}
                clearcoat={0.6}
                transparent
                opacity={0.22 + (0.5 - Math.abs(t)) * 0.18}
                depthWrite={false}
              />
              <Edges color={i % 2 === 0 ? '#d9d0ff' : '#9fe6f2'} threshold={20} />
            </RoundedBox>
          </group>
        )
      })}
    </group>
  )
}

function Orbits() {
  return (
    <group rotation={[1.2, 0.25, 0.1]}>
      <mesh>
        <torusGeometry args={[1.55, 0.007, 8, 160]} />
        <meshBasicMaterial color="#79d8eb" transparent opacity={0.7} />
      </mesh>
      <mesh rotation={[0.55, 0.7, 0]}>
        <torusGeometry args={[1.85, 0.005, 8, 160]} />
        <meshBasicMaterial color="#ae9aff" transparent opacity={0.5} />
      </mesh>
    </group>
  )
}

// The fan's bisector points along +x; turning by -BASE_YAW faces it toward the camera at a
// three-quarter angle, so the still pose already reads as an open book.
const BASE_YAW = -1.15

function Core({ animate, parallax, variant }: { animate: boolean; parallax: boolean; variant: CoreVariant }) {
  const root = useRef<Group>(null)
  useFrame((state) => {
    const g = root.current
    if (!g || !animate) return
    // Slow orbit as a gentle sway around the readable pose (never edge-on).
    const sway = Math.sin(state.clock.elapsedTime * 0.25) * 0.35
    const px = parallax ? state.pointer.x * 0.2 : 0
    const py = parallax ? -state.pointer.y * 0.1 : 0
    g.rotation.y += (BASE_YAW + sway + px - g.rotation.y) * 0.05
    g.rotation.x += (0.12 + py - g.rotation.x) * 0.05
  })
  return (
    <group scale={variant === 'hero' ? 1 : 1.05}>
      <Float speed={animate ? 1.2 : 0} rotationIntensity={0} floatIntensity={animate ? 0.5 : 0}>
        <group ref={root} rotation={[0.12, BASE_YAW, 0.04]}>
          <group position={[-0.5, 0, 0]}>
            <Pages spread={2.2} />
            {/* Luminous center sits inside the fan, between the pages. */}
            <mesh position={[0.55, 0.05, 0]}>
              <sphereGeometry args={[0.075, 24, 24]} />
              <meshStandardMaterial color="#ffffff" emissive="#d8ceff" emissiveIntensity={2.2} />
            </mesh>
            <pointLight position={[0.55, 0.05, 0]} color="#b9a8ff" intensity={4} distance={3} />
          </group>
          <Orbits />
        </group>
      </Float>
      {variant === 'hero' && (
        <Sparkles count={24} scale={[5, 4, 4]} size={1.6} speed={animate ? 0.25 : 0} color="#cfe9ff" opacity={0.6} />
      )}
    </group>
  )
}

function useActive(ref: React.RefObject<HTMLDivElement | null>): boolean {
  // Pause rendering when the scene is offscreen or the tab is hidden.
  const [visible, setVisible] = useState(true)
  const [pageVisible, setPageVisible] = useState(() => document.visibilityState === 'visible')
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const io = new IntersectionObserver(([entry]) => setVisible(Boolean(entry?.isIntersecting)))
    io.observe(el)
    const onVis = () => setPageVisible(document.visibilityState === 'visible')
    document.addEventListener('visibilitychange', onVis)
    return () => {
      io.disconnect()
      document.removeEventListener('visibilitychange', onVis)
    }
  }, [ref])
  return visible && pageVisible
}

export default function KnowledgeCore({
  className,
  variant = 'accent',
  animate,
}: {
  className?: string
  variant?: CoreVariant
  animate: boolean
}): ReactNode {
  const wrapper = useRef<HTMLDivElement>(null)
  const active = useActive(wrapper)
  const parallax = animate && variant === 'hero' && window.matchMedia('(pointer: fine)').matches
  const frameloop = !animate ? 'demand' : active ? 'always' : 'never'

  return (
    // R3F puts inline width/height 100% on its own container, so sizing lives on this wrapper.
    <div ref={wrapper} className={className} aria-hidden>
      <Canvas
        dpr={[1, 1.5]}
        camera={{ position: [0, 0.3, 6.4], fov: 38 }}
        gl={{ alpha: true, antialias: true, powerPreference: 'low-power' }}
        frameloop={frameloop}
        tabIndex={-1}
      >
        <ambientLight intensity={0.5} />
        {/* Soft side lighting from the left, cool rim from the right. */}
        <directionalLight position={[-4, 2, 3]} intensity={1.6} color="#e9e4ff" />
        <directionalLight position={[4, -1, -2]} intensity={0.8} color="#79d8eb" />
        <Core animate={animate} parallax={parallax} variant={variant} />
      </Canvas>
    </div>
  )
}
