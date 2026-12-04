import { zodResolver } from '@hookform/resolvers/zod'
import { ArrowLeft, KeyRound } from 'lucide-react'
import { motion } from 'motion/react'
import { useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link, Navigate, useNavigate } from 'react-router'
import { toast } from 'sonner'
import { z } from 'zod'

import { ApiError } from '@/shared/api/client'
import { useAuth } from '@/shared/auth/context'
import { FullScreenLoader } from '@/shared/auth/guards'
import { errorMessage } from '@/shared/i18n'
import { Button } from '@/shared/ui/button'
import { PasswordInput } from '@/shared/ui/password-input'
import { Field } from '@/shared/ui/primitives'

import { PasswordStrength } from './PasswordStrength'

const schema = z
  .object({
    current: z.string().min(1, 'auth.passwordRequired'),
    next: z
      .string()
      .min(8, 'auth.passwordRules')
      .max(128, 'auth.passwordRules')
      .regex(/[A-Za-z]/, 'auth.passwordRules')
      .regex(/\d/, 'auth.passwordRules'),
    confirm: z.string(),
  })
  .refine((v) => v.next === v.confirm, { path: ['confirm'], message: 'auth.passwordsMismatch' })
type Values = z.infer<typeof schema>

/**
 * Two flows: forced (first login or after a reset; the session is restricted until done) and
 * voluntary (from the account menu). Both need the current password, as the backend requires.
 */
export function ChangePasswordPage() {
  const { t } = useTranslation()
  const { status, me, changePassword, logout } = useAuth()
  const navigate = useNavigate()
  const [serverError, setServerError] = useState<string | null>(null)
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { current: '', next: '', confirm: '' },
    shouldFocusError: true,
  })
  const nextPassword = useWatch({ control: form.control, name: 'next' })

  if (status === 'loading') return <FullScreenLoader />
  if (status === 'anonymous') return <Navigate to="/login" replace />
  if (status === 'authenticated' && me && !me.can_change_password) {
    return <Navigate to={me.user_type === 'student' ? '/cabinet' : '/'} replace />
  }
  const forced = status === 'password_change'
  const errors = form.formState.errors
  const msg = (m?: string) => (m ? t(m) : undefined)

  const onSubmit = form.handleSubmit(async (values) => {
    setServerError(null)
    try {
      // The backend returns a full session; AuthProvider swaps the token and loads /me.
      await changePassword(values.current, values.next)
      toast.success(t('auth.changed'))
      navigate('/', { replace: true })
    } catch (error) {
      const text = errorMessage(error)
      const code = error instanceof ApiError ? error.code : ''
      if (code === 'INVALID_CURRENT_PASSWORD') {
        form.setError('current', { message: text }, { shouldFocus: true })
      } else if (code === 'PASSWORD_TOO_WEAK' || code === 'PASSWORD_REUSED') {
        form.setError('next', { message: text }, { shouldFocus: true })
      } else {
        setServerError(text) // form input is preserved on recoverable errors
      }
    }
  })

  return (
    <div className="relative grid min-h-dvh place-items-center p-4">
      <div className="aurora" />
      <motion.div
        initial={{ opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.35 }}
        className="glass w-full max-w-md rounded-2xl p-6 sm:p-8"
      >
        {!forced && (
          <Link to="/" className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted hover:text-text">
            <ArrowLeft className="size-4" /> {t('common.back')}
          </Link>
        )}
        <div className="mb-4 inline-flex size-11 items-center justify-center rounded-xl bg-primary/15 text-primary">
          <KeyRound className="size-5" />
        </div>
        <h1 className="font-display text-2xl font-semibold">{t('auth.changeTitle')}</h1>
        <p className="mt-1 text-sm text-muted">{forced ? t('auth.changeForcedSubtitle') : t('auth.changeSubtitle')}</p>
        {serverError && (
          <p
            role="alert"
            className="mt-4 rounded-xl border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger"
          >
            {serverError}
          </p>
        )}
        <form onSubmit={onSubmit} className="mt-6 grid gap-4" noValidate>
          <Field label={t('auth.currentPassword')} htmlFor="current" error={msg(errors.current?.message)}>
            <PasswordInput
              id="current"
              autoComplete="current-password"
              autoFocus
              aria-invalid={Boolean(errors.current)}
              {...form.register('current')}
            />
          </Field>
          <Field label={t('auth.newPassword')} htmlFor="next" error={msg(errors.next?.message)}>
            <PasswordInput
              id="next"
              autoComplete="new-password"
              aria-invalid={Boolean(errors.next)}
              {...form.register('next')}
            />
          </Field>
          <PasswordStrength value={nextPassword} />
          <Field label={t('auth.confirmPassword')} htmlFor="confirm" error={msg(errors.confirm?.message)}>
            <PasswordInput
              id="confirm"
              autoComplete="new-password"
              aria-invalid={Boolean(errors.confirm)}
              {...form.register('confirm')}
            />
          </Field>
          <div className="mt-2 flex flex-col-reverse gap-2 sm:flex-row">
            {forced && (
              <Button type="button" variant="ghost" onClick={() => void logout()}>
                {t('nav.logout')}
              </Button>
            )}
            <Button type="submit" className="flex-1" loading={form.formState.isSubmitting}>
              {t('common.save')}
            </Button>
          </div>
        </form>
      </motion.div>
    </div>
  )
}
