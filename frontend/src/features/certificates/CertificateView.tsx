import { Award } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import type { Certificate } from '@/shared/api/types'
import { formatDate } from '@/shared/lib/utils'

export function verifyUrl(code: string): string {
  return `${window.location.origin}/verify/${code}`
}

/** The certificate itself, laid out for an A4 landscape page. */
export function CertificateView({ cert }: { cert: Certificate }) {
  const { t } = useTranslation()
  return (
    <article
      aria-label={t('certificates.one')}
      className="relative mx-auto aspect-[1.414] w-full max-w-4xl overflow-hidden rounded-2xl border-[10px] border-double border-primary/50 bg-white p-[5%] text-center text-neutral-900 shadow-xl print:max-w-none print:rounded-none print:shadow-none"
    >
      <div className="flex h-full flex-col items-center justify-between">
        <div className="grid justify-items-center gap-2">
          <div className="flex items-center gap-2 font-display text-lg font-semibold text-neutral-700">
            <img src="/favicon.svg" alt="" className="size-8" />
            {t('app.name')}
          </div>
          <p className="font-display text-[clamp(1.5rem,4vw,2.75rem)] font-semibold tracking-wide text-[#1d4ed8] uppercase">
            {t('certificates.heading')}
          </p>
        </div>
        <div className="grid justify-items-center gap-2">
          <p className="text-sm text-neutral-600">{t('certificates.awardedTo')}</p>
          <p className="font-display text-[clamp(1.5rem,4.5vw,3rem)] leading-tight font-semibold">
            {cert.student_name}
          </p>
          <p className="max-w-xl text-neutral-700">{t('certificates.completed', { course: cert.course_title })}</p>
          <p className="text-sm text-neutral-600">
            {t('certificates.groupLine', { group: cert.group_name })}
            {cert.attendance_percent !== null && ` · ${t('certificates.attendance')}: ${cert.attendance_percent}%`}
            {cert.score_percent !== null && ` · ${t('certificates.score')}: ${cert.score_percent}%`}
          </p>
        </div>
        <div className="grid w-full grid-cols-3 items-end gap-4 text-xs text-neutral-600">
          <div className="text-left">
            <p>{t('certificates.issuedAt')}</p>
            <p className="text-sm font-medium text-neutral-900">{formatDate(cert.issued_at)}</p>
          </div>
          <Award className="mx-auto size-14 text-[#d97706]" aria-hidden />
          <div className="text-right">
            <p>{t('certificates.code')}</p>
            <p className="font-mono text-sm font-semibold tracking-wider text-neutral-900">{cert.code}</p>
            <p className="break-all">{verifyUrl(cert.code)}</p>
          </div>
        </div>
      </div>
      {cert.revoked_at && (
        <div className="absolute inset-0 grid place-items-center bg-white/70">
          <p className="-rotate-12 rounded-xl border-4 border-red-600 px-6 py-2 font-display text-3xl font-bold text-red-600 uppercase">
            {t('certificates.revoked')}
          </p>
        </div>
      )}
    </article>
  )
}
