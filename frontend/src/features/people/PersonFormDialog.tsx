import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'

import { ApiError } from '@/shared/api/client'
import {
  useBranches,
  useCreatePerson,
  useRoles,
  useUpdatePerson,
  type PeopleKind,
  type PersonInput,
} from '@/shared/api/queries'
import type { User } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/context'
import { errorMessage } from '@/shared/i18n'
import { Button } from '@/shared/ui/button'
import { Dialog } from '@/shared/ui/dialog'
import { PasswordInput } from '@/shared/ui/password-input'
import { Field, Input, Select } from '@/shared/ui/primitives'

// Same rules as the backend schemas (users/schemas.py, core/security.py).
const PHONE_RE = /^(\+?998)?\d{9}$/
const USERNAME_RE = /^[a-z][a-z0-9._]{2,31}$/

const schema = z
  .object({
    full_name: z.string().trim().min(2, 'staff.nameInvalid').max(200, 'staff.nameInvalid'),
    phone: z
      .string()
      .trim()
      .refine((v) => v === '' || PHONE_RE.test(v.replace(/[\s\-()]/g, '')), 'staff.phoneInvalid'),
    username: z
      .string()
      .trim()
      .refine((v) => v === '' || USERNAME_RE.test(v.toLowerCase()), 'staff.usernameInvalid'),
    email: z.union([z.literal(''), z.email('staff.emailInvalid')]),
    branch_id: z.string(),
    role_id: z.string(),
    password_mode: z.enum(['auto', 'manual']),
    password: z.string().max(128),
  })
  .refine((v) => v.phone !== '' || v.username !== '', { path: ['phone'], message: 'staff.identifierRequired' })
  .refine(
    (v) =>
      v.password_mode === 'auto' || (v.password.length >= 8 && /[A-Za-z]/.test(v.password) && /\d/.test(v.password)),
    {
      path: ['password'],
      message: 'auth.passwordRules',
    },
  )

type FormValues = z.infer<typeof schema>

const orNull = (v: string) => (v.trim() === '' ? null : v.trim())

// Backend error codes that belong to a specific field.
const FIELD_ERRORS: Record<string, keyof FormValues> = {
  PHONE_TAKEN: 'phone',
  USERNAME_TAKEN: 'username',
  LOGIN_IDENTIFIER_REQUIRED: 'phone',
  BRANCH_REQUIRED: 'branch_id',
  BRANCH_NOT_FOUND: 'branch_id',
  BRANCH_OUT_OF_SCOPE: 'branch_id',
  ROLE_USER_TYPE_MISMATCH: 'role_id',
  PERMISSION_ESCALATION: 'role_id',
  SCOPE_ESCALATION: 'role_id',
  PASSWORD_TOO_WEAK: 'password',
}

/**
 * Create/edit form for staff and students. A server-generated password is handed to the
 * parent through `onCreated` and shown once; it is never stored by this component.
 */
export function PersonFormDialog({
  kind,
  open,
  person,
  onClose,
  onCreated,
}: {
  kind: PeopleKind
  open: boolean
  person: User | null
  onClose: () => void
  onCreated: (user: User, generatedPassword: string | null) => void
}) {
  const { t } = useTranslation()
  const { me, can } = useAuth()
  const branches = useBranches()
  const roles = useRoles()
  const create = useCreatePerson(kind)
  const update = useUpdatePerson(kind)
  const isStaff = kind === 'staff'
  const editing = person !== null
  // Only center-wide users pick a branch; branch-scoped admins always work in their own branch.
  const canPickBranch = me?.data_scope === 'all' && can('branch.view')
  const staffRoles = (roles.data ?? []).filter((r) => r.user_type === 'staff')

  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    shouldFocusError: true,
    defaultValues: {
      full_name: '',
      phone: '',
      username: '',
      email: '',
      branch_id: '',
      role_id: '',
      password_mode: 'auto',
      password: '',
    },
  })

  useEffect(() => {
    if (!open) return
    form.reset({
      full_name: person?.full_name ?? '',
      phone: person?.phone ?? '',
      username: person?.username ?? '',
      email: person?.email ?? '',
      branch_id: person?.branch_id ?? '',
      role_id: person?.role.id ?? '',
      password_mode: 'auto',
      password: '',
    })
  }, [open, person, form])

  const mode = useWatch({ control: form.control, name: 'password_mode' })
  const errors = form.formState.errors
  const msg = (m?: string) => (m ? t(m) : undefined)

  function buildInput(values: FormValues): PersonInput {
    const input: PersonInput = {
      full_name: values.full_name.trim(),
      phone: orNull(values.phone),
      username: orNull(values.username),
      email: orNull(values.email),
    }
    if (canPickBranch && values.branch_id) input.branch_id = values.branch_id
    if (isStaff) input.role_id = values.role_id
    return input
  }

  /** On edit, send only what changed so untouched fields are never cleared. */
  function changedOnly(input: PersonInput, original: User): Partial<PersonInput> {
    const out: Partial<PersonInput> = {}
    if (input.full_name !== original.full_name) out.full_name = input.full_name
    if (input.phone !== original.phone) out.phone = input.phone
    if (input.username !== original.username) out.username = input.username
    if (input.email !== original.email) out.email = input.email
    if (input.branch_id !== undefined && input.branch_id !== original.branch_id) out.branch_id = input.branch_id
    if (input.role_id !== undefined && input.role_id !== original.role.id) out.role_id = input.role_id
    return out
  }

  async function onSubmit(values: FormValues) {
    if (isStaff && !values.role_id) {
      form.setError('role_id', { message: 'staff.roleRequired' }, { shouldFocus: true })
      return
    }
    const input = buildInput(values)
    try {
      if (editing) {
        const patch = changedOnly(input, person)
        if (Object.keys(patch).length === 0) {
          toast(t('staff.noChanges'))
          onClose()
          return
        }
        await update.mutateAsync({ id: person.id, input: patch })
        toast.success(t('staff.updated'))
        onClose()
      } else {
        if (values.password_mode === 'manual') input.password = values.password
        const result = await create.mutateAsync(input)
        form.reset() // drop any manual password from form state right away
        toast.success(isStaff ? t('staff.created') : t('students.created'))
        onCreated(result.user, result.generated_password)
      }
    } catch (error) {
      // Keep the user's input; attach the error to its field when we know which one.
      const field = error instanceof ApiError ? FIELD_ERRORS[error.code] : undefined
      if (field) form.setError(field, { message: errorMessage(error) }, { shouldFocus: true })
      else toast.error(errorMessage(error))
    }
  }

  const titleKey = isStaff
    ? editing
      ? 'staff.editTitle'
      : 'staff.add'
    : editing
      ? 'students.editTitle'
      : 'students.add'

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => !o && onClose()}
      size="lg"
      title={t(titleKey)}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="person-form" loading={create.isPending || update.isPending}>
            {editing ? t('common.save') : t('common.create')}
          </Button>
        </>
      }
    >
      <form id="person-form" noValidate onSubmit={form.handleSubmit(onSubmit)} className="grid gap-4 sm:grid-cols-2">
        <Field
          label={t('staff.fullName')}
          htmlFor="full_name"
          error={msg(errors.full_name?.message)}
          className="sm:col-span-2"
        >
          <Input
            id="full_name"
            autoFocus
            autoComplete="off"
            aria-invalid={Boolean(errors.full_name)}
            {...form.register('full_name')}
          />
        </Field>
        <Field label={t('staff.phone')} htmlFor="phone" error={msg(errors.phone?.message)}>
          <Input
            id="phone"
            inputMode="tel"
            autoComplete="off"
            placeholder="+998 90 123 45 67"
            aria-invalid={Boolean(errors.phone)}
            {...form.register('phone')}
          />
        </Field>
        <Field label={t('staff.username')} htmlFor="username" error={msg(errors.username?.message)}>
          <Input
            id="username"
            autoComplete="off"
            aria-invalid={Boolean(errors.username)}
            {...form.register('username')}
          />
        </Field>
        <Field
          label={
            <>
              {t('staff.email')} <span className="text-muted">({t('common.optional')})</span>
            </>
          }
          htmlFor="email"
          error={msg(errors.email?.message)}
        >
          <Input
            id="email"
            type="email"
            autoComplete="off"
            aria-invalid={Boolean(errors.email)}
            {...form.register('email')}
          />
        </Field>
        {canPickBranch && (
          <Field label={t('staff.branch')} htmlFor="branch_id" error={msg(errors.branch_id?.message)}>
            <Select id="branch_id" aria-invalid={Boolean(errors.branch_id)} {...form.register('branch_id')}>
              <option value="">—</option>
              {(branches.data ?? [])
                .filter((b) => b.is_active || b.id === person?.branch_id)
                .map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
            </Select>
          </Field>
        )}
        {isStaff && (
          <Field label={t('staff.role')} htmlFor="role_id" error={msg(errors.role_id?.message)}>
            <Select id="role_id" aria-invalid={Boolean(errors.role_id)} {...form.register('role_id')}>
              <option value="">—</option>
              {staffRoles.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name} · {t(`roles.scopes.${r.data_scope}`)}
                </option>
              ))}
            </Select>
          </Field>
        )}
        {!editing && (
          <fieldset className="grid gap-3 rounded-xl border border-border/70 bg-surface-2/40 p-4 sm:col-span-2">
            <legend className="px-1 text-sm font-medium">{t('staff.passwordMode')}</legend>
            <div className="flex flex-wrap gap-4 text-sm">
              <label className="flex cursor-pointer items-center gap-2">
                <input type="radio" value="auto" className="accent-primary" {...form.register('password_mode')} />
                {t('staff.passwordAuto')}
              </label>
              <label className="flex cursor-pointer items-center gap-2">
                <input type="radio" value="manual" className="accent-primary" {...form.register('password_mode')} />
                {t('staff.passwordManual')}
              </label>
            </div>
            {mode === 'manual' && (
              <Field
                label={t('auth.password')}
                htmlFor="new-password"
                error={msg(errors.password?.message)}
                hint={t('auth.passwordRules')}
              >
                <PasswordInput
                  id="new-password"
                  autoComplete="new-password"
                  aria-invalid={Boolean(errors.password)}
                  {...form.register('password')}
                />
              </Field>
            )}
            <p className="text-xs text-muted">{t('staff.mustChange')}</p>
          </fieldset>
        )}
      </form>
    </Dialog>
  )
}
