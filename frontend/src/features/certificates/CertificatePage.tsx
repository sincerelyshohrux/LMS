import { ArrowLeft, Award, Printer } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { CabinetShell } from '@/features/cabinet/CabinetShell'
import { useCertificate } from '@/shared/api/growth'
import { DataState } from '@/shared/components/DataState'
import { AnimatedPage } from '@/shared/components/motion'
import { Button } from '@/shared/ui/button'
import { Skeleton } from '@/shared/ui/primitives'

import { CertificateDesign } from './CertificateDesign'

function Body({ mine }: { mine: boolean }) {
  const { t } = useTranslation()
  const { certId = '' } = useParams()
  const cert = useCertificate(certId, mine)
  const back = mine ? '/cabinet' : cert.data ? `/groups/${cert.data.group_id}?tab=certificates` : '/groups'
  return (
    <div className="grid gap-4">
      <div className="no-print flex flex-wrap items-center justify-between gap-2">
        <Link to={back} className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-text">
          <ArrowLeft className="size-4" /> {t('common.back')}
        </Link>
        {cert.data && (
          <Button variant="secondary" onClick={() => window.print()}>
            <Printer className="size-4" /> {t('progress.print')}
          </Button>
        )}
      </div>
      <DataState
        query={cert}
        isEmpty={!cert.data}
        emptyIcon={<Award />}
        skeleton={<Skeleton className="aspect-[1.414] w-full rounded-2xl" />}
      >
        {cert.data && (
          <div className="print-area">
            {/* A certificate prints on one A4 landscape sheet without margins. */}
            <style>{'@media print { @page { size: A4 landscape; margin: 0 } }'}</style>
            <CertificateDesign cert={{ ...cert.data, revoked: cert.data.revoked_at !== null }} />
          </div>
        )}
      </DataState>
    </div>
  )
}

/** Staff: one certificate, ready to print. */
export function CertificatePage() {
  return (
    <AnimatedPage>
      <Body mine={false} />
    </AnimatedPage>
  )
}

/** Student: their own certificate. */
export function MyCertificatePage() {
  return (
    <CabinetShell>
      <Body mine />
    </CabinetShell>
  )
}
