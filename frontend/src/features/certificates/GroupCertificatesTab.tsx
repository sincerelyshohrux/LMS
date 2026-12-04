import { Award, Ban, ExternalLink, FileBadge, Settings2, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { UploadButton } from '@/features/media/UploadButton'
import {
  useCertificateDocument,
  useGroupCertificates,
  useIssueCertificates,
  useRevokeCertificate,
  useSetCertificateDocument,
  useSetCertificateRules,
} from '@/shared/api/growth'
import { MEDIA_RULES } from '@/shared/api/media'
import type { CertificateCandidate, CertificateRules } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/context'
import { DataState } from '@/shared/components/DataState'
import { errorMessage } from '@/shared/i18n'
import { formatBytes, formatDate } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Dialog } from '@/shared/ui/dialog'
import { Badge, Card, Input, Label, Switch, Table, Td, Th } from '@/shared/ui/primitives'
import { PromptDialog } from '@/shared/ui/prompt-dialog'
import { useSyncOnChange } from '@/shared/lib/useSyncOnChange'

const pct = (v: number | null) => (v === null ? '—' : `${v}%`)

/** Who in the group qualifies for a certificate, and issuing / revoking them. */
export function GroupCertificatesTab({ groupId }: { groupId: string }) {
  const { t } = useTranslation()
  const { can } = useAuth()
  const manage = can('certificate.manage')
  const data = useGroupCertificates(groupId)
  const issue = useIssueCertificates(groupId)
  const revoke = useRevokeCertificate()
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [force, setForce] = useState(false)
  const [revoking, setRevoking] = useState<string | null>(null)
  const [rulesOpen, setRulesOpen] = useState(false)
  const rows = data.data?.candidates ?? []
  const open = rows.filter((c) => !c.certificate)

  useSyncOnChange([groupId], () => setSelected(new Set()))

  function toggle(id: string) {
    setSelected((s) => {
      const next = new Set(s)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  function selectEligible() {
    setSelected(new Set(open.filter((c) => c.eligible).map((c) => c.student.id)))
  }

  function submit() {
    issue.mutate(
      { student_ids: [...selected], force },
      {
        onSuccess: (r) => {
          const skipped = Object.keys(r.skipped).length
          toast.success(t('certificates.issued', { count: r.issued.length }))
          if (skipped) toast.warning(t('certificates.skipped', { count: skipped }))
          setSelected(new Set())
          setForce(false)
        },
        onError: (e) => toast.error(errorMessage(e)),
      },
    )
  }

  return (
    <Card className="grid gap-0">
      <div className="flex flex-wrap items-center gap-3 border-b border-border/70 p-4">
        <div className="min-w-48 flex-1">
          <h2 className="font-display text-lg font-semibold">{t('certificates.title')}</h2>
          {data.data && (
            <p className="text-sm text-muted">
              {t('certificates.rulesLine', {
                attendance: data.data.rules.min_attendance,
                score: data.data.rules.min_score,
              })}
            </p>
          )}
        </div>
        {manage && (
          <>
            <Button variant="ghost" size="sm" onClick={() => setRulesOpen(true)}>
              <Settings2 className="size-4" /> {t('certificates.rules')}
            </Button>
            <Button variant="secondary" size="sm" onClick={selectEligible} disabled={!open.some((c) => c.eligible)}>
              {t('certificates.selectEligible')}
            </Button>
          </>
        )}
      </div>
      <DataState
        query={data}
        isEmpty={rows.length === 0}
        emptyIcon={<Award />}
        emptyTitle={t('certificates.noMembers')}
      >
        <div className="overflow-x-auto">
          <Table>
            <thead>
              <tr>
                {manage && (
                  <Th className="w-10">
                    <span className="sr-only">{t('certificates.select')}</span>
                  </Th>
                )}
                <Th>{t('certificates.student')}</Th>
                <Th className="text-right">{t('certificates.attendance')}</Th>
                <Th className="text-right">{t('certificates.score')}</Th>
                <Th>{t('certificates.result')}</Th>
                <Th>{t('certificates.one')}</Th>
              </tr>
            </thead>
            <tbody>
              {rows.map((c) => (
                <CandidateRow
                  key={c.student.id}
                  c={c}
                  manage={manage}
                  checked={selected.has(c.student.id)}
                  onToggle={() => toggle(c.student.id)}
                  onRevoke={(id) => setRevoking(id)}
                />
              ))}
            </tbody>
          </Table>
        </div>
      </DataState>
      {manage && selected.size > 0 && (
        <div className="flex flex-wrap items-center justify-end gap-3 border-t border-border/70 p-4">
          <div className="flex items-center gap-2">
            <Switch id="cert-force" checked={force} onCheckedChange={setForce} />
            <Label htmlFor="cert-force" className="text-sm">
              {t('certificates.force')}
            </Label>
          </div>
          <Button onClick={submit} loading={issue.isPending}>
            <Award className="size-4" /> {t('certificates.issue', { count: selected.size })}
          </Button>
        </div>
      )}
      <PromptDialog
        open={revoking !== null}
        onOpenChange={(o) => !o && setRevoking(null)}
        title={t('certificates.revokeTitle')}
        label={t('certificates.revokeReason')}
        maxLength={300}
        submitLabel={t('certificates.revoke')}
        loading={revoke.isPending}
        onSubmit={(reason) =>
          revoking &&
          revoke.mutate(
            { id: revoking, reason },
            {
              onSuccess: () => {
                toast.success(t('certificates.revokedToast'))
                setRevoking(null)
              },
              onError: (e) => toast.error(errorMessage(e)),
            },
          )
        }
      />
      {data.data && <RulesDialog open={rulesOpen} onOpenChange={setRulesOpen} rules={data.data.rules} />}
    </Card>
  )
}

function CandidateRow({
  c,
  manage,
  checked,
  onToggle,
  onRevoke,
}: {
  c: CertificateCandidate
  manage: boolean
  checked: boolean
  onToggle: () => void
  onRevoke: (id: string) => void
}) {
  const { t } = useTranslation()
  const id = `cert-pick-${c.student.id}`
  return (
    <tr>
      {manage && (
        <Td>
          {!c.certificate && (
            <input
              id={id}
              type="checkbox"
              checked={checked}
              onChange={onToggle}
              className="size-4 accent-[var(--color-primary)]"
              aria-label={t('certificates.selectStudent', { name: c.student.full_name })}
            />
          )}
        </Td>
      )}
      <Td className="font-medium">{c.student.full_name}</Td>
      <Td className="text-right tabular">{pct(c.attendance_percent)}</Td>
      <Td className="text-right tabular">{pct(c.score_percent)}</Td>
      <Td>
        <Badge tone={c.eligible ? 'success' : 'neutral'}>
          {c.eligible ? t('certificates.eligible') : t('certificates.notEligible')}
        </Badge>
      </Td>
      <Td>
        {c.certificate ? (
          <div className="flex flex-wrap items-center gap-2">
            <Link
              to={`/certificates/${c.certificate.id}`}
              className="inline-flex items-center gap-1 font-mono text-xs text-primary hover:underline"
            >
              {c.certificate.code} <ExternalLink className="size-3" aria-hidden />
            </Link>
            <span className="text-xs text-muted">{formatDate(c.certificate.issued_at)}</span>
            {c.certificate.manual && <Badge tone="warning">{t('certificates.manual')}</Badge>}
            {manage && (
              <Button
                variant="ghost"
                size="icon"
                aria-label={t('certificates.revoke')}
                onClick={() => onRevoke(c.certificate!.id)}
              >
                <Ban className="size-4" />
              </Button>
            )}
          </div>
        ) : (
          <span className="text-muted">—</span>
        )}
      </Td>
    </tr>
  )
}

function RulesDialog({
  open,
  onOpenChange,
  rules,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  rules: CertificateRules
}) {
  const { t } = useTranslation()
  const save = useSetCertificateRules()
  const [draft, setDraft] = useState({ a: String(rules.min_attendance), s: String(rules.min_score) })
  useSyncOnChange([open, rules], () => {
    if (open) setDraft({ a: String(rules.min_attendance), s: String(rules.min_score) })
  })
  const valid = (v: string) => v.trim() !== '' && Number.isInteger(Number(v)) && Number(v) >= 0 && Number(v) <= 100
  const ok = valid(draft.a) && valid(draft.s)

  function submit(e: FormEvent) {
    e.preventDefault()
    if (!ok) return
    save.mutate(
      { min_attendance: Number(draft.a), min_score: Number(draft.s) },
      {
        onSuccess: () => {
          toast.success(t('certificates.rulesSaved'))
          onOpenChange(false)
        },
        onError: (err) => toast.error(errorMessage(err)),
      },
    )
  }

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={t('certificates.rules')}
      description={t('certificates.rulesHint')}
      footer={
        <>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="cert-rules" disabled={!ok} loading={save.isPending}>
            {t('common.save')}
          </Button>
        </>
      }
    >
      <form id="cert-rules" onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
        <label htmlFor="cr-att" className="grid gap-1 text-sm text-muted">
          {t('certificates.minAttendance')}
          <Input
            id="cr-att"
            type="number"
            min={0}
            max={100}
            value={draft.a}
            onChange={(e) => setDraft((d) => ({ ...d, a: e.target.value }))}
            className="tabular"
          />
        </label>
        <label htmlFor="cr-score" className="grid gap-1 text-sm text-muted">
          {t('certificates.minScore')}
          <Input
            id="cr-score"
            type="number"
            min={0}
            max={100}
            value={draft.s}
            onChange={(e) => setDraft((d) => ({ ...d, s: e.target.value }))}
            className="tabular"
          />
        </label>
      </form>
      <DocumentSection enabled={open} />
    </Dialog>
  )
}

/** The centre's licence picture: saved right away, printed next to the QR on every certificate. */
function DocumentSection({ enabled }: { enabled: boolean }) {
  const { t } = useTranslation()
  const doc = useCertificateDocument(enabled)
  const save = useSetCertificateDocument()
  const url = doc.data?.image_url

  function set(imageId: string | null) {
    save.mutate(imageId, {
      onSuccess: () => toast.success(t('certificates.document.saved')),
      onError: (err) => toast.error(errorMessage(err)),
    })
  }

  return (
    <div className="mt-5 grid gap-2 border-t border-border/70 pt-4">
      <Label>{t('certificates.document.title')}</Label>
      <div className="flex items-center gap-3">
        <div className="flex size-24 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-dashed border-border bg-surface-2 p-1">
          {url ? (
            <img src={url} alt={t('certificates.document.title')} className="block size-full object-contain" />
          ) : (
            <FileBadge className="size-8 text-muted" aria-hidden />
          )}
        </div>
        <div className="grid gap-2">
          <UploadButton purpose="certificate_image" onUploaded={(media) => set(media.id)}>
            {url ? t('certificates.document.replace') : t('certificates.document.upload')}
          </UploadButton>
          {url && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="w-fit"
              loading={save.isPending}
              onClick={() => set(null)}
            >
              <Trash2 /> {t('certificates.document.remove')}
            </Button>
          )}
          <p className="text-xs text-muted">
            {t('certificates.document.hint', { max: formatBytes(MEDIA_RULES.certificate_image.maxBytes) })}
          </p>
        </div>
      </div>
    </div>
  )
}
