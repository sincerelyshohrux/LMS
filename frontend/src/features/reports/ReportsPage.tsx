import {
  CalendarCheck,
  Download,
  FileSpreadsheet,
  GraduationCap,
  HandCoins,
  Wallet,
  type LucideIcon,
} from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { useGroups } from '@/shared/api/academics'
import { downloadReport, type ReportKind } from '@/shared/api/reports'
import { useAuth } from '@/shared/auth/AuthProvider'
import { AnimatedPage } from '@/shared/components/motion'
import { PageHeader } from '@/shared/components/PageHeader'
import { errorMessage } from '@/shared/i18n'
import { todayTashkent } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Card, Field, Input, Select } from '@/shared/ui/primitives'

function ReportCard({
  icon: Icon,
  title,
  hint,
  kind,
  params,
  disabled = false,
  children,
}: {
  icon: LucideIcon
  title: string
  hint: string
  kind: ReportKind
  params: Record<string, string | undefined>
  disabled?: boolean
  children?: ReactNode
}) {
  const { t, i18n } = useTranslation()
  const [busy, setBusy] = useState(false)

  async function download() {
    setBusy(true)
    try {
      await downloadReport(kind, { ...params, lang: i18n.language === 'ru' ? 'ru' : 'uz' })
    } catch (e) {
      toast.error(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="grid content-between gap-4 p-5">
      <div className="flex items-start gap-3">
        <div className="rounded-xl bg-success/12 p-2.5 text-success">
          <Icon className="size-5" aria-hidden />
        </div>
        <div className="min-w-0">
          <h2 className="font-display text-lg font-semibold">{title}</h2>
          <p className="text-sm text-muted">{hint}</p>
        </div>
      </div>
      {children && <div className="grid gap-3 sm:grid-cols-2">{children}</div>}
      <Button className="w-fit" onClick={() => void download()} loading={busy} disabled={disabled}>
        <Download /> {t('reports.download')}
      </Button>
    </Card>
  )
}

function GroupSelect({ id, value, onChange }: { id: string; value: string; onChange: (v: string) => void }) {
  const { t } = useTranslation()
  const groups = useGroups({ offset: 0, limit: 100 })
  return (
    <Field label={t('reports.group')} htmlFor={id}>
      <Select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{t('reports.pickGroup')}</option>
        {(groups.data?.items ?? []).map((g) => (
          <option key={g.id} value={g.id}>
            {g.name} · {g.course.title}
          </option>
        ))}
      </Select>
    </Field>
  )
}

function MonthInput({ id, value, onChange }: { id: string; value: string; onChange: (v: string) => void }) {
  const { t } = useTranslation()
  return (
    <Field label={t('reports.month')} htmlFor={id}>
      <Input id={id} type="month" value={value} onChange={(e) => onChange(e.target.value)} required />
    </Field>
  )
}

/** Excel exports: money for those who see payments, attendance and grades per group. */
export function ReportsPage() {
  const { t } = useTranslation()
  const { can } = useAuth()
  const thisMonth = todayTashkent().slice(0, 7)
  const [payMonth, setPayMonth] = useState(thisMonth)
  const [attGroup, setAttGroup] = useState('')
  const [attMonth, setAttMonth] = useState(thisMonth)
  const [gradeGroup, setGradeGroup] = useState('')
  const money = can('payment.view')

  return (
    <AnimatedPage className="grid gap-5">
      <PageHeader title={t('reports.title')} subtitle={t('reports.subtitle')} />
      <div className="grid gap-4 lg:grid-cols-2">
        {money && (
          <ReportCard
            icon={Wallet}
            title={t('reports.payments')}
            hint={t('reports.paymentsHint')}
            kind="payments"
            params={{ month: payMonth }}
            disabled={!payMonth}
          >
            <MonthInput id="rp-pay-month" value={payMonth} onChange={setPayMonth} />
          </ReportCard>
        )}
        {money && (
          <ReportCard
            icon={HandCoins}
            title={t('reports.debtors')}
            hint={t('reports.debtorsHint')}
            kind="debtors"
            params={{}}
          />
        )}
        <ReportCard
          icon={CalendarCheck}
          title={t('reports.attendance')}
          hint={t('reports.attendanceHint')}
          kind="attendance"
          params={{ group_id: attGroup, month: attMonth }}
          disabled={!attGroup || !attMonth}
        >
          <GroupSelect id="rp-att-group" value={attGroup} onChange={setAttGroup} />
          <MonthInput id="rp-att-month" value={attMonth} onChange={setAttMonth} />
        </ReportCard>
        <ReportCard
          icon={GraduationCap}
          title={t('reports.grades')}
          hint={t('reports.gradesHint')}
          kind="grades"
          params={{ group_id: gradeGroup }}
          disabled={!gradeGroup}
        >
          <GroupSelect id="rp-grade-group" value={gradeGroup} onChange={setGradeGroup} />
        </ReportCard>
      </div>
      <p className="flex items-center gap-2 text-xs text-muted">
        <FileSpreadsheet className="size-4" aria-hidden /> {t('reports.note')}
      </p>
    </AnimatedPage>
  )
}
