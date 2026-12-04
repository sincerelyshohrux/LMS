import { ArrowLeft, LineChart as LineIcon } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { useStudentProgress } from '@/shared/api/growth'
import { useCoinsEnabled } from '@/shared/api/rewards'
import { DataState } from '@/shared/components/DataState'
import { AnimatedPage } from '@/shared/components/motion'
import { Skeleton } from '@/shared/ui/primitives'

import { ProgressReport } from './ProgressReport'

/** Staff view of one student's progress (only the groups in the viewer's scope). */
export function StudentProgressPage() {
  const { t } = useTranslation()
  const { studentId = '' } = useParams()
  const [months, setMonths] = useState(6)
  const progress = useStudentProgress(studentId, months)
  const coins = useCoinsEnabled()

  return (
    <AnimatedPage>
      <Link
        to="/students"
        className="no-print mb-3 inline-flex items-center gap-1.5 text-sm text-muted hover:text-text"
      >
        <ArrowLeft className="size-4" /> {t('nav.students')}
      </Link>
      <DataState
        query={progress}
        isEmpty={!progress.data}
        emptyIcon={<LineIcon />}
        emptyTitle={t('progress.noGroups')}
        skeleton={<Skeleton className="h-96 rounded-2xl" />}
      >
        {progress.data && (
          <ProgressReport data={progress.data} months={months} onMonths={setMonths} showCoins={coins} />
        )}
      </DataState>
    </AnimatedPage>
  )
}
