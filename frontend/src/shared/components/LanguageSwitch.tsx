import { Check, Languages } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { currentLanguage, LANGUAGES, setLanguage } from '@/shared/i18n'
import { Menu, MenuItem } from '@/shared/ui/menu'

/** UI language picker; the choice is remembered in this browser. */
export function LanguageSwitch() {
  const { t } = useTranslation()
  const active = currentLanguage()
  return (
    <Menu
      trigger={
        <button
          type="button"
          aria-label={`${t('common.language')}: ${t(`languages.${active}`)}`}
          title={t('common.language')}
          className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-xl px-2.5 text-sm font-medium text-muted hover:bg-surface-2 hover:text-text [&_svg]:size-4"
        >
          <Languages aria-hidden />
          {active.toUpperCase()}
        </button>
      }
    >
      {LANGUAGES.map((lng) => (
        <MenuItem key={lng} lang={lng} onSelect={() => setLanguage(lng)}>
          <Check aria-hidden className={lng === active ? 'opacity-100' : 'opacity-0'} />
          {t(`languages.${lng}`)}
        </MenuItem>
      ))}
    </Menu>
  )
}
