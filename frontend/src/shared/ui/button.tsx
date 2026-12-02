import { cva, type VariantProps } from 'class-variance-authority'
import { LoaderCircle } from 'lucide-react'
import { Slot } from 'radix-ui'
import type { ButtonHTMLAttributes } from 'react'

import { cn } from '@/shared/lib/utils'

const buttonVariants = cva(
  'relative inline-flex focus-visible:ring-4 focus-visible:ring-ring/30 shrink-0 cursor-pointer items-center justify-center gap-2 rounded-xl text-sm font-medium whitespace-nowrap transition-all duration-200 select-none disabled:pointer-events-none disabled:opacity-50 active:scale-[0.97] [&_svg]:size-4 [&_svg]:shrink-0',
  {
    variants: {
      variant: {
        primary:
          'bg-gradient-to-r from-primary to-primary-strong text-primary-fg font-semibold shadow-[0_8px_24px_-10px_hsl(var(--glow)/0.7)] hover:shadow-[0_10px_30px_-8px_hsl(var(--glow)/0.85)] hover:brightness-105',
        secondary: 'bg-surface-2 text-text hover:bg-surface-2/70 border border-border',
        outline: 'border border-border bg-transparent hover:bg-surface-2',
        ghost: 'bg-transparent hover:bg-surface-2 text-muted hover:text-text',
        // Solid, unmistakable button for the final step of a destructive confirmation.
        destructive: 'bg-danger text-bg font-semibold hover:brightness-110',
        danger:
          'bg-danger/15 text-danger border border-danger/30 hover:bg-danger hover:text-bg',
      },
      size: {
        sm: 'h-8 px-3 text-xs',
        md: 'h-10 px-4',
        lg: 'h-12 px-6 text-base',
        icon: 'size-9',
      },
    },
    defaultVariants: { variant: 'primary', size: 'md' },
  },
)

export interface ButtonProps
  extends ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean
  loading?: boolean
}

export function Button({
  className,
  variant,
  size,
  asChild = false,
  loading = false,
  disabled,
  children,
  ...props
}: ButtonProps) {
  const Comp = asChild ? Slot.Root : 'button'
  return (
    <Comp
      className={cn(buttonVariants({ variant, size }), className)}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...props}
    >
      {/* Slot needs exactly one child, so the spinner is only rendered on real buttons. */}
      {asChild ? (
        children
      ) : (
        <>
          {loading && <LoaderCircle className="animate-spin" aria-hidden />}
          {children}
        </>
      )}
    </Comp>
  )
}
