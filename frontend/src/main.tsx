import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import './index.css'
import '@/shared/i18n'

import { App } from '@/app/App'
import { installErrorReporting } from '@/shared/lib/reportError'

installErrorReporting()

const root = document.getElementById('root')
if (!root) throw new Error('#root element is missing')

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
