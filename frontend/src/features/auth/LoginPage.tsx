import { zodResolver } from '@hookform/resolvers/zod'
import { Eye, EyeOff, Lock, ShieldCheck, User } from 'lucide-react'
import { motion } from 'motion/react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Navigate, useLocation, useNavigate } from 'react-router'
import { z } from 'zod'

import { useAuth } from '@/shared/auth/AuthProvider'
import { errorMessage } from '@/shared/i18n'
import { KnowledgeCoreScene } from '@/shared/three'
import { Button } from '@/shared/ui/button'
import { Field, Input } from '@/shared/ui/primitives'
import { LanguageSwitch } from '@/shared/components/LanguageSwitch'
import { ThemeToggle } from '@/shared/components/ThemeToggle'

const schema = z.object({
  identifier: z.string().trim().min(3, 'auth.identifierInvalid').max(64, 'auth.identifierInvalid'),
  password: z.string().min(1, 'auth.passwordRequired').max(128),
})
type FormValues = z.infer<typeof schema>

export function LoginPage() {
  const { t } = useTranslation()
  const { login, status, me, sessionEndedNotice } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [showPassword, setShowPassword] = useState(false)
  const [serverError, setServerError] = useState<string | null>(null)
  const form = useForm<FormValues>({ resolver: zodResolver(schema), defaultValues: { identifier: '', password: '' } })

  if (status === 'authenticated' && me) {
    return <Navigate to={me.user_type === 'student' ? '/cabinet' : '/'} replace />
  }

  const onSubmit = form.handleSubmit(async ({ identifier, password }) => {
    setServerError(null)
    try {
      const scope = await login(identifier, password)
      if (scope === 'password_change') {
        navigate('/change-password', { replace: true })
      } else {
        const from = (location.state as { from?: string } | null)?.from
        navigate(from && from !== '/login' ? from : '/', { replace: true })
      }
    } catch (error) {
      setServerError(errorMessage(error))
      form.setValue('password', '')
    }
  })

  const errors = form.formState.errors
  const alert = serverError ?? (sessionEndedNotice ? t('auth.sessionEnded') : null)

  return (
    <div className="relative grid min-h-dvh overflow-hidden lg:grid-cols-[55fr_45fr]">
      <div className="aurora" />
      <div className="fixed top-3 right-3 z-20 flex items-center gap-1 lg:top-4 lg:right-4">
        <LanguageSwitch />
        <ThemeToggle />
      </div>

      {/* Artwork: full field on desktop, a shallow header on phones so the form stays in reach. */}
      <section className="relative flex h-44 flex-col justify-between overflow-hidden px-4 pt-4 sm:h-56 lg:h-auto lg:p-10">
        <div className="relative z-10 flex items-center gap-3">
          <img src="/favicon.svg" alt="" className="size-9 lg:size-10" />
          <span className="font-display text-lg font-semibold lg:text-xl">{t('app.name')}</span>
        </div>
        <KnowledgeCoreScene variant="hero" className="absolute inset-0 lg:inset-x-0 lg:top-10 lg:bottom-28" />
        <motion.p
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.15, duration: 0.5 }}
          className="relative z-10 hidden max-w-md font-display text-4xl leading-tight font-semibold lg:block"
        >
          <span className="gradient-text">{t('app.tagline')}</span>
        </motion.p>
      </section>

      <section className="relative flex items-start justify-center px-4 pb-8 lg:items-center lg:p-8">
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35, ease: [0.2, 0.8, 0.2, 1] }}
          className="glass w-full max-w-sm rounded-2xl p-6 shadow-2xl shadow-black/20 sm:p-8"
        >
          <h1 className="font-display text-2xl font-semibold">{t('auth.title')}</h1>
          <p className="mt-1 text-sm text-muted">{t('auth.subtitle')}</p>

          {alert && (
            <motion.p
              key={alert}
              role="alert"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1, x: [0, -6, 6, -3, 0] }}
              transition={{ duration: 0.35 }}
              className="mt-5 rounded-xl border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger"
            >
              {alert}
            </motion.p>
          )}

          <form onSubmit={onSubmit} className="mt-6 grid gap-4" noValidate>
            <Field
              label={t('auth.identifier')}
              htmlFor="identifier"
              error={errors.identifier?.message && t(errors.identifier.message)}
            >
              <div className="relative">
                <User className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" />
                <Input
                  id="identifier"
                  autoComplete="username"
                  autoFocus
                  inputMode="text"
                  placeholder={t('auth.identifierPlaceholder')}
                  className="pl-9"
                  aria-invalid={Boolean(errors.identifier)}
                  {...form.register('identifier')}
                />
              </div>
            </Field>
            <Field
              label={t('auth.password')}
              htmlFor="password"
              error={errors.password?.message && t(errors.password.message)}
            >
              <div className="relative">
                <Lock className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" />
                <Input
                  id="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  className="px-9"
                  aria-invalid={Boolean(errors.password)}
                  {...form.register('password')}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute top-1/2 right-1.5 -translate-y-1/2 cursor-pointer rounded-lg p-2 text-muted hover:text-text"
                  aria-label={showPassword ? t('common.hidePassword') : t('common.showPassword')}
                  aria-pressed={showPassword}
                >
                  {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                </button>
              </div>
            </Field>
            <Button type="submit" size="lg" loading={form.formState.isSubmitting} className="mt-2 w-full">
              {form.formState.isSubmitting ? t('auth.submitting') : t('auth.submit')}
            </Button>
          </form>
          <p className="mt-6 flex items-start gap-2 text-xs text-muted">
            <ShieldCheck className="mt-0.5 size-4 shrink-0 text-success" />
            {t('auth.closedSystem')}
          </p>
        </motion.div>
      </section>
    </div>
  )
}
