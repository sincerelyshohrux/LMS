import { ArrowLeft } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { ProgressReport } from '@/features/progress/ProgressReport'
import { useMyProgress } from '@/shared/api/growth'
import { useCoinsEnabled } from '@/shared/api/rewards'
import { DataState } from '@/shared/components/DataState'
import { Skeleton } from '@/shared/ui/primitives'

import { CabinetShell } from './CabinetShell'

/** The student's own progress report. */
export function MyProgressPage() {
  const { t } = useTranslation()
  const [months, setMonths] = useState(6)
  const progress = useMyProgress(months)
  const coins = useCoinsEnabled()
  return (
    <CabinetShell>
      <Link
        to="/cabinet"
        className="no-print inline-flex w-fit items-center gap-1.5 text-sm text-muted hover:text-text"
      >
        <ArrowLeft className="size-4" /> {t('common.back')}
      </Link>
      <DataState query={progress} isEmpty={!progress.data} skeleton={<Skeleton className="h-96 rounded-2xl" />}>
        {progress.data && (
          <ProgressReport data={progress.data} months={months} onMonths={setMonths} showCoins={coins} />
        )}
      </DataState>
    </CabinetShell>
  )
}
