import { encode } from 'uqr'

/** A QR code drawn as one SVG path (no canvas, prints sharply). */
export function QrCode({ value, className, label }: { value: string; className?: string; label: string }) {
  const { data, size } = encode(value, { ecc: 'M', border: 0 })
  let d = ''
  data.forEach((row, y) =>
    row.forEach((on, x) => {
      if (on) d += `M${x},${y}h1v1h-1z`
    }),
  )
  return (
    <svg
      viewBox={`-1 -1 ${size + 2} ${size + 2}`}
      className={className}
      role="img"
      aria-label={label}
      shapeRendering="crispEdges"
    >
      <rect x={-1} y={-1} width={size + 2} height={size + 2} fill="#fff" />
      <path d={d} fill="#0f1b3d" />
    </svg>
  )
}
