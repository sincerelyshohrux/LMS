import { ArrowDown, ArrowUp, Plus, Save, Trash2, X } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { useSetQuestions, type QuestionInput } from '@/shared/api/quizzes'
import type { QuestionKind, QuizDetail } from '@/shared/api/types'
import { errorMessage } from '@/shared/i18n'
import { cn } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Card, Field, Input, Select, Textarea } from '@/shared/ui/primitives'

const MAX_QUESTIONS = 100
const MAX_OPTIONS = 10

interface DraftOption {
  key: string
  id?: string
  text: string
  correct: boolean
}

interface DraftQuestion {
  key: string
  kind: QuestionKind
  prompt: string
  points: string
  options: DraftOption[]
  accepted: string
}

let seq = 0
const nextKey = () => `k${++seq}`

const blankOption = (): DraftOption => ({ key: nextKey(), text: '', correct: false })

function blankQuestion(): DraftQuestion {
  return {
    key: nextKey(),
    kind: 'single',
    prompt: '',
    points: '1',
    options: [blankOption(), blankOption()],
    accepted: '',
  }
}

function toDrafts(quiz: QuizDetail): DraftQuestion[] {
  return quiz.questions.map((q) => ({
    key: nextKey(),
    kind: q.kind,
    prompt: q.prompt,
    points: String(q.points),
    options: q.options.map((o) => ({ key: nextKey(), id: o.id, text: o.text, correct: Boolean(o.correct) })),
    accepted: (q.accepted_answers ?? []).join('\n'),
  }))
}

/** Mirrors the API's shape rules so mistakes are shown next to the question. */
function problem(q: DraftQuestion): string | null {
  if (!q.prompt.trim()) return 'prompt'
  if (!/^\d+$/.test(q.points) || +q.points < 1 || +q.points > 100) return 'points'
  if (q.kind === 'text') return q.accepted.split('\n').some((a) => a.trim()) ? null : 'text'
  const filled = q.options.filter((o) => o.text.trim())
  if (filled.length < 2) return 'options'
  const correct = filled.filter((o) => o.correct).length
  if (q.kind === 'single' && correct !== 1) return 'single'
  if (q.kind === 'multiple' && correct < 1) return 'multiple'
  return null
}

function toInput(q: DraftQuestion): QuestionInput {
  return {
    kind: q.kind,
    prompt: q.prompt.trim(),
    points: Number(q.points),
    options:
      q.kind === 'text'
        ? []
        : q.options.filter((o) => o.text.trim()).map((o) => ({ id: o.id, text: o.text.trim(), correct: o.correct })),
    accepted_answers:
      q.kind === 'text'
        ? q.accepted
            .split('\n')
            .map((a) => a.trim())
            .filter(Boolean)
        : [],
  }
}

export function QuestionEditor({ quiz }: { quiz: QuizDetail }) {
  const { t } = useTranslation()
  const save = useSetQuestions(quiz.id)
  const [initial, setInitial] = useState(() => toDrafts(quiz))
  const [drafts, setDrafts] = useState(initial)
  const [showErrors, setShowErrors] = useState(false)
  const strip = (list: DraftQuestion[]) => JSON.stringify(list.map(toInput))
  const dirty = useMemo(() => strip(drafts) !== strip(initial), [drafts, initial])

  function patch(key: string, change: Partial<DraftQuestion>) {
    setDrafts((list) => list.map((q) => (q.key === key ? { ...q, ...change } : q)))
  }

  function patchOption(q: DraftQuestion, optKey: string, change: Partial<DraftOption>) {
    let options = q.options.map((o) => (o.key === optKey ? { ...o, ...change } : o))
    // Single choice: marking one option correct clears the others.
    if (q.kind === 'single' && change.correct) options = options.map((o) => ({ ...o, correct: o.key === optKey }))
    patch(q.key, { options })
  }

  function changeKind(q: DraftQuestion, kind: QuestionKind) {
    let options = q.options.length >= 2 ? q.options : [...q.options, blankOption(), blankOption()].slice(0, 2)
    if (kind === 'single') {
      const first = options.find((o) => o.correct)?.key
      options = options.map((o) => ({ ...o, correct: o.key === first }))
    }
    patch(q.key, { kind, options })
  }

  function move(index: number, delta: number) {
    setDrafts((list) => {
      const next = [...list]
      next.splice(index + delta, 0, ...next.splice(index, 1))
      return next
    })
  }

  async function onSave() {
    if (drafts.some((q) => problem(q))) {
      setShowErrors(true)
      toast.error(t('quizzes.fixErrors'))
      return
    }
    try {
      const saved = await save.mutateAsync(drafts.map(toInput))
      const fresh = toDrafts(saved)
      setInitial(fresh)
      setDrafts(fresh)
      setShowErrors(false)
      toast.success(t('quizzes.saved'))
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  return (
    <div className="grid gap-3">
      {drafts.length === 0 && <p className="py-6 text-center text-sm text-muted">{t('quizzes.noQuestions')}</p>}
      <ol className="grid gap-3">
        {drafts.map((q, i) => {
          const issue = showErrors ? problem(q) : null
          return (
            <li key={q.key}>
              <Card className={cn('grid gap-3 p-4', issue && 'border-danger/50')}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold">{t('quizzes.question', { n: i + 1 })}</h3>
                  <div className="flex gap-1">
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={t('quizzes.moveUp')}
                      disabled={i === 0}
                      onClick={() => move(i, -1)}
                    >
                      <ArrowUp />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={t('quizzes.moveDown')}
                      disabled={i === drafts.length - 1}
                      onClick={() => move(i, 1)}
                    >
                      <ArrowDown />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={t('quizzes.removeQuestion')}
                      onClick={() => setDrafts((list) => list.filter((x) => x.key !== q.key))}
                    >
                      <Trash2 />
                    </Button>
                  </div>
                </div>
                <Field label={t('quizzes.prompt')} htmlFor={`${q.key}-prompt`}>
                  <Textarea
                    id={`${q.key}-prompt`}
                    className="min-h-16"
                    maxLength={5000}
                    value={q.prompt}
                    onChange={(e) => patch(q.key, { prompt: e.target.value })}
                  />
                </Field>
                <div className="grid grid-cols-[minmax(0,1fr)_6rem] gap-3">
                  <Field label={t('quizzes.kind')} htmlFor={`${q.key}-kind`}>
                    <Select
                      id={`${q.key}-kind`}
                      value={q.kind}
                      onChange={(e) => changeKind(q, e.target.value as QuestionKind)}
                    >
                      {(['single', 'multiple', 'text'] as const).map((k) => (
                        <option key={k} value={k}>
                          {t(`quizzes.kinds.${k}`)}
                        </option>
                      ))}
                    </Select>
                  </Field>
                  <Field label={t('quizzes.pointsLabel')} htmlFor={`${q.key}-points`}>
                    <Input
                      id={`${q.key}-points`}
                      inputMode="numeric"
                      value={q.points}
                      onChange={(e) => patch(q.key, { points: e.target.value })}
                    />
                  </Field>
                </div>

                {q.kind === 'text' ? (
                  <Field label={t('quizzes.acceptedAnswers')} htmlFor={`${q.key}-acc`} hint={t('quizzes.acceptedHint')}>
                    <Textarea
                      id={`${q.key}-acc`}
                      className="min-h-16"
                      value={q.accepted}
                      onChange={(e) => patch(q.key, { accepted: e.target.value })}
                    />
                  </Field>
                ) : (
                  <ul className="grid gap-2">
                    {q.options.map((o, oi) => (
                      <li key={o.key} className="flex items-center gap-2">
                        <input
                          type={q.kind === 'single' ? 'radio' : 'checkbox'}
                          name={`${q.key}-correct`}
                          className="size-4 shrink-0 cursor-pointer accent-success"
                          aria-label={`${t('quizzes.correct')}: ${t('quizzes.option', { n: oi + 1 })}`}
                          checked={o.correct}
                          onChange={(e) => patchOption(q, o.key, { correct: e.target.checked })}
                        />
                        <Input
                          aria-label={t('quizzes.option', { n: oi + 1 })}
                          placeholder={t('quizzes.option', { n: oi + 1 })}
                          maxLength={1000}
                          value={o.text}
                          onChange={(e) => patchOption(q, o.key, { text: e.target.value })}
                        />
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={t('quizzes.removeOption')}
                          disabled={q.options.length <= 2}
                          onClick={() => patch(q.key, { options: q.options.filter((x) => x.key !== o.key) })}
                        >
                          <X />
                        </Button>
                      </li>
                    ))}
                    {q.options.length < MAX_OPTIONS && (
                      <li>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => patch(q.key, { options: [...q.options, blankOption()] })}
                        >
                          <Plus /> {t('quizzes.addOption')}
                        </Button>
                      </li>
                    )}
                  </ul>
                )}
                {issue && (
                  <p role="alert" className="text-sm text-danger">
                    {t(`quizzes.invalid.${issue}`)}
                  </p>
                )}
              </Card>
            </li>
          )
        })}
      </ol>

      <div className="sticky bottom-3 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-border/70 bg-surface/90 p-3 backdrop-blur">
        <Button
          variant="secondary"
          size="sm"
          disabled={drafts.length >= MAX_QUESTIONS}
          onClick={() => setDrafts((list) => [...list, blankQuestion()])}
        >
          <Plus /> {t('quizzes.addQuestion')}
        </Button>
        <div className="flex items-center gap-3">
          {dirty && <span className="text-xs text-warning">{t('quizzes.unsaved')}</span>}
          <Button size="sm" disabled={!dirty} loading={save.isPending} onClick={() => void onSave()}>
            <Save /> {t('quizzes.saveQuestions')}
          </Button>
        </div>
      </div>
    </div>
  )
}
