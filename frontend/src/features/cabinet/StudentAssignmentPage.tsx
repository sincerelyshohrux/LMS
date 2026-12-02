import { ArrowLeft, Lock, Send } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router'
import { toast } from 'sonner'

import { Deadline, Review, StateBadge, SubmissionBody } from '@/features/assignments/ui'
import { MaterialList } from '@/features/media/MaterialList'
import { UploadButton } from '@/features/media/UploadButton'
import { useMyAssignment, useSubmitAssignment } from '@/shared/api/assignments'
import type { MediaFile, MyAssignmentDetail } from '@/shared/api/types'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { Markdown } from '@/shared/components/Markdown'
import { errorMessage } from '@/shared/i18n'
import { formatDateTime } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Badge, Card, Field, Input, Textarea } from '@/shared/ui/primitives'

import { CabinetShell } from './CabinetShell'

export function StudentAssignmentPage() {
  const { t } = useTranslation()
  const { assignmentId = '' } = useParams()
  const [params] = useSearchParams()
  const assignment = useMyAssignment(assignmentId)
  const groupId = params.get('g') ?? assignment.data?.group_id
  const back = groupId ? `/cabinet/groups/${groupId}?tab=assignments` : '/cabinet'

  return (
    <CabinetShell>
      <Link to={back} className="inline-flex w-fit items-center gap-1.5 text-sm text-muted hover:text-text">
        <ArrowLeft className="size-4" /> {t('assignments.backToAssignments')}
      </Link>
      <DataState query={assignment} isEmpty={false} skeleton={<RowsSkeleton rows={6} className="h-10" />}>
        {assignment.data && <AssignmentView a={assignment.data} />}
      </DataState>
    </CabinetShell>
  )
}

function AssignmentView({ a }: { a: MyAssignmentDetail }) {
  const { t } = useTranslation()
  const latest = a.submissions[0]
  return (
    <>
      <header className="grid gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <StateBadge state={a.state} />
          <Badge tone="primary">{t('assignments.points', { count: a.max_score })}</Badge>
          <Badge>{t(`assignments.types.${a.submission_type}`)}</Badge>
        </div>
        <h1 className="font-display text-[26px] leading-tight font-semibold">{a.title}</h1>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
          <Deadline deadline={a.deadline} />
          {a.allow_late && <span>{t('assignments.lateAllowed')}</span>}
          {a.lesson && <span>{a.lesson.title}</span>}
        </div>
      </header>

      <Card className="grid gap-4 p-5">
        {a.description.trim() ? <Markdown>{a.description}</Markdown> : <p className="text-sm text-muted">—</p>}
        {a.attachments.length > 0 && <MaterialList materials={a.attachments} />}
      </Card>

      {latest && latest.status !== 'submitted' && (
        <section aria-labelledby="teacher-review" className="grid gap-2">
          <h2 id="teacher-review" className="text-sm font-semibold">
            {t('assignments.teacherFeedback')}
          </h2>
          <Review submission={latest} maxScore={a.max_score} />
        </section>
      )}

      {a.can_submit ? (
        <SubmitForm a={a} />
      ) : (
        a.blocked_reason && (
          <p className="flex items-center gap-2 rounded-xl border border-border bg-surface-2/50 px-3 py-2.5 text-sm text-muted">
            <Lock className="size-4 shrink-0" aria-hidden /> {t(`assignments.blocked.${a.blocked_reason}`)}
          </p>
        )
      )}

      {a.submissions.length > 0 && (
        <section aria-labelledby="my-versions" className="grid gap-3">
          <h2 id="my-versions" className="font-display text-lg font-semibold">
            {t('assignments.myVersions')}
          </h2>
          {a.submissions.map((s, i) => (
            <Card key={s.id} className="grid gap-3 p-4">
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <Badge tone={i === 0 ? 'primary' : 'neutral'}>{t('assignments.version', { n: s.version })}</Badge>
                <StateBadge state={s.status} />
                {s.is_late && <Badge tone="danger">{t('assignments.late')}</Badge>}
                <span className="text-xs text-muted tabular">{formatDateTime(s.submitted_at)}</span>
              </div>
              <SubmissionBody submission={s} />
              {i > 0 && <Review submission={s} maxScore={a.max_score} />}
            </Card>
          ))}
        </section>
      )}
    </>
  )
}

function SubmitForm({ a }: { a: MyAssignmentDetail }) {
  const { t } = useTranslation()
  const submit = useSubmitAssignment(a.id)
  const [text, setText] = useState('')
  const [link, setLink] = useState('')
  const [files, setFiles] = useState<MediaFile[]>([])
  const [linkError, setLinkError] = useState<string>()
  const ready =
    a.submission_type === 'text'
      ? text.trim() !== ''
      : a.submission_type === 'link'
        ? link.trim() !== ''
        : files.length > 0

  async function send() {
    if (a.submission_type === 'link' && !/^https?:\/\/\S+$/i.test(link.trim())) {
      setLinkError(t('errors.LINK_REQUIRED'))
      return
    }
    try {
      await submit.mutateAsync({
        text: text.trim() || undefined,
        link: a.submission_type === 'link' ? link.trim() : undefined,
        file_ids: files.map((f) => f.id),
      })
      toast.success(t('assignments.submitted'))
      setText('')
      setLink('')
      setFiles([])
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  return (
    <Card className="grid gap-4 p-5">
      <h2 className="font-display text-lg font-semibold">{t('assignments.yourAnswer')}</h2>
      {a.submission_type === 'link' && (
        <Field label={t('assignments.answerLink')} htmlFor="sub-link" error={linkError}>
          <Input
            id="sub-link"
            type="url"
            inputMode="url"
            placeholder="https://"
            value={link}
            maxLength={2000}
            aria-invalid={Boolean(linkError)}
            onChange={(e) => {
              setLink(e.target.value)
              setLinkError(undefined)
            }}
          />
        </Field>
      )}
      {a.submission_type === 'file' && (
        <div className="grid gap-2">
          <p className="text-sm font-medium">{t('assignments.files')}</p>
          {files.length > 0 && (
            <MaterialList materials={files} onRemove={(m) => setFiles((l) => l.filter((f) => f.id !== m.id))} />
          )}
          {files.length < 10 && (
            <UploadButton
              purpose="submission_file"
              multiple
              onUploaded={(m) => setFiles((l) => [...l, m].slice(0, 10))}
            >
              {t('assignments.addFile')}
            </UploadButton>
          )}
        </div>
      )}
      <Field
        label={a.submission_type === 'text' ? t('assignments.answerText') : t('assignments.comment')}
        htmlFor="sub-text"
      >
        <Textarea
          id="sub-text"
          className={a.submission_type === 'text' ? 'min-h-40' : 'min-h-20'}
          value={text}
          maxLength={50_000}
          onChange={(e) => setText(e.target.value)}
        />
      </Field>
      <div>
        <Button disabled={!ready} loading={submit.isPending} onClick={() => void send()}>
          <Send /> {a.submissions.length > 0 ? t('assignments.resubmit') : t('assignments.submit')}
        </Button>
      </div>
    </Card>
  )
}
