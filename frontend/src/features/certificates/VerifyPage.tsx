import { BadgeCheck, Printer, Search, ShieldX } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'

import { ApiError } from '@/shared/api/client'
import { useVerifyCertificate } from '@/shared/api/growth'
import { LanguageSwitch } from '@/shared/components/LanguageSwitch'
import { ThemeToggle } from '@/shared/components/ThemeToggle'
import { errorMessage } from '@/shared/i18n'
import { Button } from '@/shared/ui/button'
import { Card, Field, Input, Skeleton } from '@/shared/ui/primitives'

import { CertificateDesign } from './CertificateDesign'

/**
 * Public page: anyone can check that a certificate code is real and see its online version
 * (the QR code on a printed certificate opens this page). No login needed.
 */
export function VerifyPage() {
  const { t } = useTranslation()
  const { code = '' } = useParams()
  const navigate = useNavigate()
  const [input, setInput] = useState(code)
  const check = useVerifyCertificate(code)
  const notFound = check.error instanceof ApiError && check.error.status === 404

  function submit(e: FormEvent) {
    e.preventDefault()
    const value = input.trim().toUpperCase()
    if (value) navigate(`/verify/${encodeURIComponent(value)}`)
  }

  return (
    <div className="min-h-dvh">
      <div className="aurora" />
      <header className="flex h-14 items-center justify-between px-4">
        <Link to="/" className="flex items-center gap-2 font-display font-semibold">
          <img src="/favicon.svg" alt="" className="size-7" />
          {t('app.name')}
        </Link>
        <div className="flex items-center gap-1">
          <LanguageSwitch />
          <ThemeToggle />
        </div>
      </header>
      <main className="mx-auto grid max-w-lg gap-4 px-4 py-8">
        <h1 className="font-display text-2xl font-semibold">{t('certificates.verifyTitle')}</h1>
        <p className="text-sm text-muted">{t('certificates.verifyHint')}</p>
        <form onSubmit={submit} className="flex items-end gap-2">
          <Field label={t('certificates.code')} htmlFor="verify-code" className="flex-1">
            <Input
              id="verify-code"
              placeholder="IM-XXXX-XXXX"
              autoCapitalize="characters"
              maxLength={20}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              className="font-mono tracking-wider"
            />
          </Field>
          <Button type="submit" disabled={!input.trim()}>
            <Search className="size-4" /> {t('certificates.check')}
          </Button>
        </form>

        {code && check.isLoading && <Skeleton className="h-40 rounded-2xl" />}
        {code && notFound && (
          <Card className="flex items-center gap-3 p-5" role="status">
            <ShieldX className="size-8 shrink-0 text-danger" aria-hidden />
            <p className="font-medium">{t('certificates.notFound')}</p>
          </Card>
        )}
        {code && check.isError && !notFound && (
          <Card className="p-5 text-sm text-danger" role="alert">
            {errorMessage(check.error)}
          </Card>
        )}
      </main>
      {check.data && (
        <section className="mx-auto grid max-w-[1200px] gap-4 px-4 pb-12">
          <Card glass className="no-print mx-auto flex w-full max-w-lg flex-wrap items-center gap-3 p-4" role="status">
            {check.data.valid ? (
              <BadgeCheck className="size-8 shrink-0 text-success" aria-hidden />
            ) : (
              <ShieldX className="size-8 shrink-0 text-danger" aria-hidden />
            )}
            <p className={`flex-1 font-semibold ${check.data.valid ? 'text-success' : 'text-danger'}`}>
              {check.data.valid ? t('certificates.valid') : t('certificates.revokedNote')}
            </p>
            <Button variant="secondary" size="sm" onClick={() => window.print()}>
              <Printer className="size-4" /> {t('progress.print')}
            </Button>
          </Card>
          <div className="print-area">
            <style>{'@media print { @page { size: A4 landscape; margin: 0 } }'}</style>
            <CertificateDesign cert={check.data} />
          </div>
        </section>
      )}
    </div>
  )
}
