import { useEffect, useRef, useState, type PointerEvent } from 'react'

import { cn } from '@/shared/lib/utils'

/** Hand-made SVG charts: one y-axis, thin marks, recessive grid, a hover tooltip per column. */

export interface Series {
  name: string
  /** A CSS colour, normally one of the --viz-* tokens. */
  color: string
}

export interface Column {
  label: string
  /** Full label for the tooltip (e.g. "Dekabr 2026"). */
  title: string
  values: (number | null)[]
}

interface ChartProps {
  series: Series[]
  columns: Column[]
  /** Axis tick text (short). */
  tick: (v: number) => string
  /** Tooltip value text (full). */
  format: (v: number) => string
  /** Fixed top of the y-scale (e.g. 100 for percents); otherwise from the data. */
  max?: number
  ariaLabel: string
  emptyText: string
}

const HEIGHT = 200
const PAD = { top: 12, right: 8, bottom: 24, left: 68 }

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const observer = new ResizeObserver(([entry]) => setWidth(Math.round(entry?.contentRect.width ?? 0)))
    observer.observe(el)
    return () => observer.disconnect()
  }, [])
  return [ref, width] as const
}

/** 0 and up to four "nice" steps covering `top`. */
function ticksFor(top: number): number[] {
  if (top <= 0) return [0, 1]
  const raw = top / 4
  const magnitude = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * magnitude).find((s) => s >= raw) ?? raw
  const out: number[] = []
  for (let v = 0; v <= top + step * 0.001; v += step) out.push(Math.round(v * 1000) / 1000)
  if (out[out.length - 1]! < top) out.push(out[out.length - 1]! + step)
  return out
}

/** A rectangle whose top corners are rounded (the data end); the baseline stays square. */
function barPath(x: number, y: number, w: number, h: number): string {
  const r = Math.min(4, w / 2, h)
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`
}

function Frame({
  width,
  ticks,
  scaleY,
  columns,
  tick,
  children,
}: {
  width: number
  ticks: number[]
  scaleY: (v: number) => number
  columns: Column[]
  tick: (v: number) => string
  children: React.ReactNode
}) {
  const band = (width - PAD.left - PAD.right) / Math.max(1, columns.length)
  return (
    <>
      {ticks.map((v) => (
        <g key={v}>
          <line
            x1={PAD.left}
            x2={width - PAD.right}
            y1={scaleY(v)}
            y2={scaleY(v)}
            className="stroke-border"
            strokeOpacity={v === 0 ? 1 : 0.5}
            strokeDasharray={v === 0 ? undefined : '2 4'}
          />
          <text x={PAD.left - 8} y={scaleY(v)} dy="0.32em" textAnchor="end" className="fill-muted text-[11px] tabular">
            {tick(v)}
          </text>
        </g>
      ))}
      {columns.map((c, i) => (
        <text
          key={c.title}
          x={PAD.left + band * (i + 0.5)}
          y={HEIGHT - 6}
          textAnchor="middle"
          className="fill-muted text-[11px]"
        >
          {c.label}
        </text>
      ))}
      {children}
    </>
  )
}

function Tooltip({
  column,
  series,
  format,
  left,
  width,
}: {
  column: Column
  series: Series[]
  format: (v: number) => string
  left: number
  width: number
}) {
  // Keep the box inside the chart: flip to the left of the pointer near the right edge.
  const flip = left > width * 0.6
  return (
    <div
      role="status"
      className="pointer-events-none absolute top-1 z-10 min-w-36 rounded-xl border border-border bg-bg-elevated/95 px-3 py-2 text-xs shadow-lg backdrop-blur"
      style={flip ? { right: width - left + 12 } : { left: left + 12 }}
    >
      <p className="mb-1 font-medium text-text">{column.title}</p>
      {series.map((s, i) => (
        <p key={s.name} className="flex items-center gap-2 text-muted">
          <span className="size-2 shrink-0 rounded-full" style={{ background: s.color }} aria-hidden />
          <span className="flex-1">{s.name}</span>
          <strong className="font-semibold text-text tabular">
            {column.values[i] === null || column.values[i] === undefined ? '—' : format(column.values[i]!)}
          </strong>
        </p>
      ))}
    </div>
  )
}

export function Legend({ series }: { series: Series[] }) {
  if (series.length < 2) return null
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
      {series.map((s) => (
        <li key={s.name} className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-sm" style={{ background: s.color }} aria-hidden />
          {s.name}
        </li>
      ))}
    </ul>
  )
}

function useHover(columns: number, width: number) {
  const [index, setIndex] = useState<number | null>(null)
  const band = (width - PAD.left - PAD.right) / Math.max(1, columns)
  function onMove(e: PointerEvent<SVGSVGElement>) {
    const box = e.currentTarget.getBoundingClientRect()
    const x = e.clientX - box.left - PAD.left
    const i = Math.floor(x / band)
    setIndex(i >= 0 && i < columns ? i : null)
  }
  return { index, setIndex, band, onMove, onLeave: () => setIndex(null) }
}

function topOf(columns: Column[], max?: number): number {
  if (max !== undefined) return max
  return Math.max(0, ...columns.flatMap((c) => c.values.map((v) => v ?? 0)))
}

/** Grouped bars: one group per column, one bar per series. */
export function BarChart({ series, columns, tick, format, max, ariaLabel, emptyText }: ChartProps) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const hover = useHover(columns.length, width)
  const ticks = ticksFor(topOf(columns, max))
  const top = ticks[ticks.length - 1]!
  const scaleY = (v: number) => PAD.top + (HEIGHT - PAD.top - PAD.bottom) * (1 - v / top)
  const empty = columns.every((c) => c.values.every((v) => !v))
  const groupWidth = Math.min(hover.band * 0.7, 18 * series.length + 2 * (series.length - 1))
  const barWidth = (groupWidth - 2 * (series.length - 1)) / series.length

  return (
    <div ref={ref} className="relative">
      {width > 0 && (
        <svg
          width={width}
          height={HEIGHT}
          role="img"
          aria-label={ariaLabel}
          onPointerMove={hover.onMove}
          onPointerLeave={hover.onLeave}
          className="block touch-pan-y"
        >
          <Frame width={width} ticks={ticks} scaleY={scaleY} columns={columns} tick={tick}>
            {hover.index !== null && (
              <rect
                x={PAD.left + hover.band * hover.index}
                y={PAD.top}
                width={hover.band}
                height={HEIGHT - PAD.top - PAD.bottom}
                className="fill-text"
                fillOpacity={0.05}
                rx={6}
              />
            )}
            {columns.map((c, i) => {
              const start = PAD.left + hover.band * (i + 0.5) - groupWidth / 2
              return c.values.map((v, j) => {
                if (!v) return null
                const y = scaleY(v)
                return (
                  <path
                    key={`${c.title}-${j}`}
                    d={barPath(start + j * (barWidth + 2), y, barWidth, scaleY(0) - y)}
                    fill={series[j]?.color}
                  />
                )
              })
            })}
          </Frame>
        </svg>
      )}
      {empty && width > 0 && (
        <p className="pointer-events-none absolute inset-x-0 top-1/3 text-center text-sm text-muted">{emptyText}</p>
      )}
      {hover.index !== null && columns[hover.index] && (
        <Tooltip
          column={columns[hover.index]!}
          series={series}
          format={format}
          left={PAD.left + hover.band * (hover.index + 0.5)}
          width={width}
        />
      )}
    </div>
  )
}

/** One line per series with point markers; months without data leave a gap. */
export function LineChart({ series, columns, tick, format, max, ariaLabel, emptyText }: ChartProps) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const hover = useHover(columns.length, width)
  const ticks = ticksFor(topOf(columns, max))
  const top = ticks[ticks.length - 1]!
  const scaleY = (v: number) => PAD.top + (HEIGHT - PAD.top - PAD.bottom) * (1 - v / top)
  const x = (i: number) => PAD.left + hover.band * (i + 0.5)
  const lines = series.map((s, j) => {
    const points = columns.map((c) => {
      const v = c.values[j]
      return v === null || v === undefined ? null : ([0, scaleY(v)] as [number, number])
    })
    points.forEach((p, i) => {
      if (p) p[0] = x(i)
    })
    let d = ''
    points.forEach((p, i) => {
      if (!p) return
      d += `${i > 0 && points[i - 1] ? 'L' : 'M'}${p[0]},${p[1]}`
    })
    return { color: s.color, name: s.name, points, d }
  })
  const empty = lines.every((l) => l.points.every((p) => p === null))

  return (
    <div ref={ref} className="relative">
      {width > 0 && (
        <svg
          width={width}
          height={HEIGHT}
          role="img"
          aria-label={ariaLabel}
          onPointerMove={hover.onMove}
          onPointerLeave={hover.onLeave}
          className="block touch-pan-y"
        >
          <Frame width={width} ticks={ticks} scaleY={scaleY} columns={columns} tick={tick}>
            {hover.index !== null && (
              <line
                x1={x(hover.index)}
                x2={x(hover.index)}
                y1={PAD.top}
                y2={HEIGHT - PAD.bottom}
                className="stroke-muted"
                strokeOpacity={0.5}
              />
            )}
            {lines.map((l) => (
              <g key={l.name}>
                <path
                  d={l.d}
                  fill="none"
                  stroke={l.color}
                  strokeWidth={2}
                  strokeLinejoin="round"
                  strokeLinecap="round"
                />
                {l.points.map((p, i) =>
                  p ? (
                    <circle
                      key={columns[i]!.title}
                      cx={p[0]}
                      cy={p[1]}
                      r={hover.index === i ? 5 : 4}
                      fill={l.color}
                      className={cn('stroke-surface')}
                      strokeWidth={2}
                    />
                  ) : null,
                )}
              </g>
            ))}
          </Frame>
        </svg>
      )}
      {empty && width > 0 && (
        <p className="pointer-events-none absolute inset-x-0 top-1/3 text-center text-sm text-muted">{emptyText}</p>
      )}
      {hover.index !== null && columns[hover.index] && (
        <Tooltip column={columns[hover.index]!} series={series} format={format} left={x(hover.index)} width={width} />
      )}
    </div>
  )
}
