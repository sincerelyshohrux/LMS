import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { formatDate } from '@/shared/lib/utils'

import { QrCode } from './QrCode'

/** What the certificate shows. The same data is public on the verification page. */
export interface CertificateFace {
  code: string
  student_name: string
  course_title: string
  group_name: string
  teacher_name: string | null
  issued_at: string
  revoked: boolean
  /** The centre's own licence/accreditation picture, printed next to the QR code. */
  document_url?: string | null
}

// Drawn at A4 landscape (297 x 210 mm at 96 dpi) and scaled to the available width.
const W = 1123
const H = 794
const INK = '#0a0d1a'
const MUTED = '#5d6579'
const GRAD = 'linear-gradient(120deg, #7c3aed 0%, #6366f1 40%, #06b6d4 100%)'
const DISPLAY = "'Space Grotesk', 'Inter', ui-sans-serif, sans-serif"

function verifyUrl(code: string): string {
  return `${window.location.origin}/verify/${code}`
}

function useScale() {
  const ref = useRef<HTMLDivElement>(null)
  const [scale, setScale] = useState(1)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const ro = new ResizeObserver(([e]) => setScale((e?.contentRect.width ?? W) / W))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  return [ref, scale] as const
}

/** Abstract shapes for the brand panel: rings, a dot grid and soft glows. */
function PanelArt() {
  const dots = []
  for (let y = 0; y < 9; y++)
    for (let x = 0; x < 7; x++) dots.push(<circle key={`${x}-${y}`} cx={x * 22} cy={y * 22} r={1.6} />)
  return (
    <svg viewBox="0 0 340 794" className="absolute inset-0 size-full" preserveAspectRatio="xMidYMid slice" aria-hidden>
      <defs>
        <radialGradient id="cm-glow" cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#ffffff" stopOpacity="0.35" />
          <stop offset="1" stopColor="#ffffff" stopOpacity="0" />
        </radialGradient>
      </defs>
      <circle cx="300" cy="60" r="190" fill="url(#cm-glow)" />
      <circle cx="20" cy="640" r="220" fill="url(#cm-glow)" opacity="0.6" />
      <g fill="none" stroke="#fff" strokeOpacity="0.22">
        <circle cx="300" cy="300" r="120" strokeWidth="1.5" />
        <circle cx="300" cy="300" r="160" strokeWidth="1" />
        <circle cx="300" cy="300" r="200" strokeWidth="0.8" strokeDasharray="4 8" />
        <path d="M-20 500 L360 340" strokeWidth="1" />
        <path d="M-20 540 L360 380" strokeWidth="0.6" />
      </g>
      <g fill="#fff" fillOpacity="0.28" transform="translate(40 190)">
        {dots}
      </g>
    </svg>
  )
}

/** Variant 2, refined: a brand panel with the year and the online QR on the left, content on the right. */
export function CertificateDesign({
  cert,
  emptySlot = false,
}: {
  cert: CertificateFace
  /** Show a dashed placeholder where the centre's licence goes when none is uploaded yet. */
  emptySlot?: boolean
}) {
  const { t } = useTranslation()
  const [ref, scale] = useScale()
  const url = verifyUrl(cert.code)
  const year = new Date(cert.issued_at).getFullYear()

  return (
    <div ref={ref} className="certificate-sheet relative w-full" style={{ height: H * scale }}>
      <article
        aria-label={t('certificates.one')}
        className="absolute top-0 left-0 grid origin-top-left grid-cols-[340px_1fr] overflow-hidden rounded-[24px] bg-white shadow-2xl print:rounded-none print:shadow-none"
        style={{ width: W, height: H, transform: `scale(${scale})`, color: INK, fontFamily: "'Inter', sans-serif" }}
      >
        {/* Brand panel */}
        <aside className="relative flex flex-col overflow-hidden p-[40px] text-white" style={{ background: GRAD }}>
          <PanelArt />
          <div className="relative flex items-center gap-3">
            <img src="/favicon.svg" alt="" className="size-11 rounded-[12px] ring-2 ring-white/40" />
            <span className="text-[20px] font-semibold tracking-tight" style={{ fontFamily: DISPLAY }}>
              {t('app.name')}
            </span>
          </div>
          <p
            className="relative mt-[64px] text-[124px] leading-[0.85] font-bold tracking-[-0.05em] text-white/95"
            style={{ fontFamily: DISPLAY }}
          >
            {year}
          </p>
          <p className="relative mt-3 text-[12px] font-semibold tracking-[0.3em] text-white/75 uppercase">
            {t('certificates.issuedAt')}: {formatDate(cert.issued_at)}
          </p>

          {/* Online version (QR) and the centre's own licence */}
          <div className="relative mt-auto rounded-[22px] border border-white/30 bg-white/15 p-3 backdrop-blur-md">
            <span
              className="inline-flex items-center gap-1.5 rounded-full bg-white px-3 py-1 text-[11px] font-bold tracking-[0.16em] whitespace-nowrap uppercase"
              style={{ color: '#4f46e5' }}
            >
              <span className="size-1.5 rounded-full bg-emerald-500 shadow-[0_0_0_3px_rgba(16,185,129,0.25)]" />
              {t('certificates.design.online')}
            </span>
            <div className="mt-3 flex items-center gap-3">
              <div className="shrink-0 rounded-[14px] bg-white p-1.5 shadow-[0_10px_30px_rgba(15,10,60,0.3)]">
                <QrCode value={url} className="size-[98px]" label={t('certificates.design.qrLabel')} />
              </div>
              {cert.document_url ? (
                <div className="size-[110px] shrink-0 overflow-hidden rounded-[14px] bg-white p-1.5 shadow-[0_10px_30px_rgba(15,10,60,0.3)]">
                  <img
                    src={cert.document_url}
                    alt={t('certificates.design.document')}
                    className="block size-full object-contain"
                  />
                </div>
              ) : (
                emptySlot && (
                  <div className="grid size-[110px] shrink-0 place-items-center rounded-[14px] border-2 border-dashed border-white/60 p-2 text-center text-[11px] leading-tight font-semibold text-white/90">
                    {t('certificates.design.document')}
                  </div>
                )
              )}
            </div>
          </div>
        </aside>

        {/* Content */}
        <section className="relative flex flex-col px-[60px] pt-[56px] pb-[48px]">
          <div
            className="pointer-events-none absolute -top-[160px] -right-[140px] size-[420px] rounded-full opacity-[0.16] blur-3xl"
            style={{ background: GRAD }}
            aria-hidden
          />
          <div className="relative flex items-center gap-3">
            <span className="h-[3px] w-[36px] rounded-full" style={{ background: GRAD }} />
            <span className="text-[12px] font-semibold tracking-[0.3em] uppercase" style={{ color: MUTED }}>
              {t('certificates.design.subtitle')}
            </span>
          </div>
          <h2
            className="relative mt-3 w-fit bg-clip-text text-[60px] leading-none font-bold tracking-[0.05em] text-transparent uppercase"
            style={{
              fontFamily: DISPLAY,
              backgroundImage: `linear-gradient(90deg, ${INK} 0%, ${INK} 55%, #6366f1 100%)`,
            }}
          >
            {t('certificates.heading')}
          </h2>

          <p className="relative mt-[52px] text-[16px] font-medium" style={{ color: MUTED }}>
            {t('certificates.design.presented')}
          </p>
          <p
            className="relative mt-2 line-clamp-2 text-[58px] leading-[1.03] font-bold tracking-[-0.035em]"
            style={{ fontFamily: DISPLAY }}
          >
            {cert.student_name}
          </p>
          <span className="relative mt-5 h-[6px] w-[120px] rounded-full" style={{ background: GRAD }} />

          <p className="relative mt-[32px] max-w-[640px] text-[18px] leading-relaxed" style={{ color: '#2a3245' }}>
            {t('certificates.design.forCourseModern')}
          </p>
          <div className="relative mt-1 flex items-center gap-4">
            <p
              className="w-fit bg-clip-text text-[42px] leading-tight font-bold tracking-[-0.02em] text-transparent"
              style={{ backgroundImage: GRAD, fontFamily: DISPLAY }}
            >
              {cert.course_title}
            </p>
            <span
              className="flex shrink-0 items-center gap-1.5 rounded-full border px-3 py-1.5 text-[12px] font-semibold"
              style={{ borderColor: '#d1fae5', background: '#ecfdf5', color: '#047857' }}
            >
              <svg viewBox="0 0 20 20" className="size-4" aria-hidden>
                <circle cx="10" cy="10" r="10" fill="#10b981" />
                <path
                  d="M5.5 10.5l3 3 6-6.5"
                  fill="none"
                  stroke="#fff"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
              {t('certificates.design.verifiedShort')}
            </span>
          </div>

          <div className="relative mt-auto grid grid-cols-[1fr_1fr_auto] items-end gap-5">
            <Tile label={t('certificates.group')} value={cert.group_name} />
            <Tile label={t('certificates.design.teacher')} value={cert.teacher_name ?? '—'} signature />
            <Badge label={t('certificates.design.verified')} />
          </div>
        </section>

        {cert.revoked && (
          <div className="absolute inset-0 grid place-items-center bg-white/65">
            <p className="-rotate-12 rounded-2xl border-[6px] border-red-600 px-10 py-3 text-[52px] font-bold tracking-widest text-red-600 uppercase">
              {t('certificates.revoked')}
            </p>
          </div>
        )}
      </article>
    </div>
  )
}

function Tile({ label, value, signature = false }: { label: string; value: string; signature?: boolean }) {
  return (
    <div className="rounded-[18px] border p-5" style={{ borderColor: '#eceef6', background: '#f7f8fc' }}>
      <p className="text-[11px] font-semibold tracking-[0.2em] uppercase" style={{ color: MUTED }}>
        {label}
      </p>
      <p className="mt-3 truncate text-[22px] font-semibold tracking-[-0.01em]" style={{ fontFamily: DISPLAY }}>
        {value}
      </p>
      {signature && <div className="mt-3 h-px w-full" style={{ background: 'rgba(15,23,60,0.18)' }} />}
    </div>
  )
}

function Badge({ label }: { label: string }) {
  return (
    <svg viewBox="0 0 120 120" className="size-[118px] shrink-0" role="img" aria-label={label}>
      <defs>
        <linearGradient id="cm-badge" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#7c3aed" />
          <stop offset="0.5" stopColor="#6366f1" />
          <stop offset="1" stopColor="#06b6d4" />
        </linearGradient>
        <path id="cm-badge-arc" d="M60 60 m-44 0 a44 44 0 1 1 88 0 a44 44 0 1 1 -88 0" />
      </defs>
      <circle cx="60" cy="60" r="57" fill="none" stroke="url(#cm-badge)" strokeWidth="2" />
      <circle cx="60" cy="60" r="34" fill="url(#cm-badge)" />
      <path
        d="M46 61 l9 9 19 -20"
        fill="none"
        stroke="#fff"
        strokeWidth="6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <text fontSize="9.5" fontWeight="700" letterSpacing="2.4" fill="#4c4f6b">
        <textPath href="#cm-badge-arc">{`${label} • ${label} • `}</textPath>
      </text>
    </svg>
  )
}
