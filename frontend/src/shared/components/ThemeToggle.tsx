import { Moon, Sun } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/shared/ui/button'

function isLight(): boolean {
  return document.documentElement.classList.contains('light')
}

export function ThemeToggle() {
  const { t } = useTranslation()
  const [light, setLight] = useState(isLight)

  function toggle() {
    const next = !light
    document.documentElement.classList.toggle('light', next)
    try {
      localStorage.setItem('theme', next ? 'light' : 'dark') // UI preference only, never secrets
    } catch {
      /* storage unavailable */
    }
    setLight(next)
  }

  return (
    <Button variant="ghost" size="icon" onClick={toggle} aria-label={t('nav.theme')} title={t('nav.theme')}>
      <AnimatePresence mode="wait" initial={false}>
        <motion.span
          key={light ? 'sun' : 'moon'}
          initial={{ rotate: -90, opacity: 0, scale: 0.6 }}
          animate={{ rotate: 0, opacity: 1, scale: 1 }}
          exit={{ rotate: 90, opacity: 0, scale: 0.6 }}
          transition={{ duration: 0.2 }}
          className="inline-flex"
        >
          {light ? <Sun /> : <Moon />}
        </motion.span>
      </AnimatePresence>
    </Button>
  )
}
