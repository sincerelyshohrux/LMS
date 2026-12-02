import { Label as LabelPrimitive, Switch as SwitchPrimitive, Tabs as TabsPrimitive } from 'radix-ui'
import { createContext, useContext, type ComponentProps, type HTMLAttributes, type ReactNode } from 'react'

import { cn, initials } from '@/shared/lib/utils'

// ---------------------------------------------------------------------------
// Form controls
// ---------------------------------------------------------------------------

const SELECT_CHEVRON =
  "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23abb3c6' stroke-width='2'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E\")"

const fieldBase =
  'h-10 w-full rounded-xl border border-border bg-bg-elevated/70 px-3 text-sm text-text placeholder:text-muted/70 transition-colors outline-none focus:border-primary focus:ring-4 focus:ring-primary/15 disabled:opacity-60 aria-[invalid=true]:border-danger aria-[invalid=true]:ring-danger/15'

// Field shares its error/hint id so controls inside it are described without manual wiring.
const FieldContext = createContext<{ describedBy?: string }>({})

export function Input({ className, ...props }: ComponentProps<'input'>) {
  const { describedBy } = useContext(FieldContext)
  return <input aria-describedby={describedBy} className={cn(fieldBase, className)} {...props} />
}

export function Textarea({ className, ...props }: ComponentProps<'textarea'>) {
  const { describedBy } = useContext(FieldContext)
  return (
    <textarea
      aria-describedby={describedBy}
      className={cn(fieldBase, 'h-auto min-h-24 resize-y py-2 leading-relaxed', className)}
      {...props}
    />
  )
}

export function Select({ className, children, ...props }: ComponentProps<'select'>) {
  const { describedBy } = useContext(FieldContext)
  return (
    <select
      aria-describedby={describedBy}
      className={cn(fieldBase, 'cursor-pointer appearance-none bg-[length:16px] bg-[right_0.6rem_center] bg-no-repeat pr-8', className)}
      style={{ backgroundImage: SELECT_CHEVRON }}
      {...props}
    >
      {children}
    </select>
  )
}

export function Label({ className, ...props }: ComponentProps<typeof LabelPrimitive.Root>) {
  return (
    <LabelPrimitive.Root
      className={cn('text-sm font-medium text-text/90', className)}
      {...props}
    />
  )
}

export function Field({
  label,
  htmlFor,
  error,
  hint,
  children,
  className,
}: {
  label: ReactNode
  htmlFor?: string
  error?: string
  hint?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <div className={cn('grid gap-1.5', className)}>
      <Label htmlFor={htmlFor}>{label}</Label>
      <FieldContext.Provider value={{ describedBy: htmlFor && (error || hint) ? `${htmlFor}-msg` : undefined }}>
        {children}
      </FieldContext.Provider>
      {error ? (
        <p id={htmlFor && `${htmlFor}-msg`} role="alert" className="text-xs text-danger">
          {error}
        </p>
      ) : hint ? (
        <p id={htmlFor && `${htmlFor}-msg`} className="text-xs text-muted">{hint}</p>
      ) : null}
    </div>
  )
}

export function Switch({ className, ...props }: ComponentProps<typeof SwitchPrimitive.Root>) {
  return (
    <SwitchPrimitive.Root
      className={cn(
        'peer inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full border border-border bg-surface-2 transition-colors data-[state=checked]:border-primary data-[state=checked]:bg-primary disabled:cursor-not-allowed disabled:opacity-40',
        className,
      )}
      {...props}
    >
      <SwitchPrimitive.Thumb className="pointer-events-none block size-5 translate-x-0.5 rounded-full bg-white shadow-md transition-transform data-[state=checked]:translate-x-[1.3rem]" />
    </SwitchPrimitive.Root>
  )
}

// ---------------------------------------------------------------------------
// Surfaces
// ---------------------------------------------------------------------------

/** Solid panel by default; `glass` is reserved for hero surfaces and overlays. */
export function Card({ className, glass = false, ...props }: HTMLAttributes<HTMLDivElement> & { glass?: boolean }) {
  return (
    <div
      className={cn(glass ? 'glass' : 'panel', 'rounded-2xl shadow-lg shadow-black/5', className)}
      {...props}
    />
  )
}

type Tone = 'neutral' | 'primary' | 'success' | 'warning' | 'danger' | 'accent'

const toneClass: Record<Tone, string> = {
  neutral: 'bg-surface-2 text-muted border-border',
  primary: 'bg-primary/12 text-primary border-primary/25',
  success: 'bg-success/12 text-success border-success/25',
  warning: 'bg-warning/12 text-warning border-warning/25',
  danger: 'bg-danger/12 text-danger border-danger/25',
  accent: 'bg-accent/12 text-accent border-accent/25',
}

export function Badge({
  tone = 'neutral',
  className,
  ...props
}: HTMLAttributes<HTMLSpanElement> & { tone?: Tone }) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap',
        toneClass[tone],
        className,
      )}
      {...props}
    />
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('animate-pulse rounded-lg bg-surface-2', className)} />
}

export function Avatar({ name, className }: { name: string; className?: string }) {
  // Stable hue per name so the same person always gets the same colour.
  let hash = 0
  for (const ch of name) hash = (hash * 31 + ch.charCodeAt(0)) % 360
  return (
    <span
      aria-hidden
      className={cn(
        'inline-flex size-9 shrink-0 items-center justify-center rounded-xl text-xs font-semibold text-white shadow-inner',
        className,
      )}
      style={{
        background: `linear-gradient(135deg, hsl(${hash} 70% 55%), hsl(${(hash + 50) % 360} 75% 45%))`,
      }}
    >
      {initials(name)}
    </span>
  )
}

export function EmptyState({ icon, title, children }: { icon?: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-16 text-center">
      {icon && <div className="rounded-2xl bg-surface-2 p-4 text-muted [&_svg]:size-7">{icon}</div>}
      <p className="font-medium">{title}</p>
      {children && <div className="text-sm text-muted">{children}</div>}
    </div>
  )
}

export function ErrorState({ title, onRetry, retryLabel }: { title: string; onRetry: () => void; retryLabel: string }) {
  return (
    <div role="alert" className="flex flex-col items-center justify-center gap-3 px-6 py-14 text-center">
      <p className="font-medium text-danger">{title}</p>
      <button
        type="button"
        onClick={onRetry}
        className="cursor-pointer rounded-xl border border-border px-4 py-2 text-sm hover:bg-surface-2"
      >
        {retryLabel}
      </button>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Tabs
// ---------------------------------------------------------------------------

export const Tabs = TabsPrimitive.Root
export const TabsContent = TabsPrimitive.Content

export function TabsList({ className, ...props }: ComponentProps<typeof TabsPrimitive.List>) {
  return (
    <TabsPrimitive.List
      className={cn(
        'inline-flex max-w-full gap-1 overflow-x-auto rounded-2xl border border-border bg-surface/60 p-1',
        className,
      )}
      {...props}
    />
  )
}

export function TabsTrigger({ className, ...props }: ComponentProps<typeof TabsPrimitive.Trigger>) {
  return (
    <TabsPrimitive.Trigger
      className={cn(
        'cursor-pointer rounded-xl px-4 py-2 text-sm font-medium whitespace-nowrap text-muted transition-all hover:text-text data-[state=active]:bg-primary data-[state=active]:text-primary-fg data-[state=active]:shadow-lg data-[state=active]:shadow-primary/25',
        className,
      )}
      {...props}
    />
  )
}

// ---------------------------------------------------------------------------
// Table
// ---------------------------------------------------------------------------

export function Table({ className, ...props }: ComponentProps<'table'>) {
  return (
    <div className="w-full overflow-x-auto">
      <table className={cn('w-full border-collapse text-[15px]', className)} {...props} />
    </div>
  )
}

export function Th({ className, ...props }: ComponentProps<'th'>) {
  return (
    <th
      className={cn(
        'border-b border-border px-4 py-3 text-left text-[13px] font-medium text-muted',
        className,
      )}
      {...props}
    />
  )
}

export function Td({ className, ...props }: ComponentProps<'td'>) {
  return <td className={cn('border-b border-border/60 px-4 py-3 align-middle', className)} {...props} />
}
