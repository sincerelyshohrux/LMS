import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MotionConfig } from 'motion/react'
import { RouterProvider } from 'react-router'
import { Toaster } from 'sonner'

import { ApiError } from '@/shared/api/client'
import { AuthProvider } from '@/shared/auth/AuthProvider'

import { router } from './router'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      refetchOnWindowFocus: false,
      // Client errors (403/404/422) will not fix themselves; only retry network/5xx once.
      retry: (count, error) => count < 1 && !(error instanceof ApiError && error.status < 500),
    },
  },
})

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      {/* reducedMotion="user": transforms become instant when the OS asks for less motion. */}
      <MotionConfig reducedMotion="user">
        <AuthProvider>
          <RouterProvider router={router} />
        </AuthProvider>
      </MotionConfig>
      <Toaster position="top-right" richColors closeButton theme="system" />
    </QueryClientProvider>
  )
}
