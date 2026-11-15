// Language picker: English, Russian, Spanish. Changing it reloads the page in the new language (i18n/index.ts).
import { Languages } from 'lucide-react'
import { LANG, LANGS, setLang, type Lang } from '../i18n'

export default function LanguageSwitch() {
  return (
    <label className="lang-switch" title="Language" data-no-translate>
      <Languages aria-hidden="true" />
      <span className="sr-only">Language</span>
      <select value={LANG} onChange={e => setLang(e.target.value as Lang)} aria-label="Language / Язык / Idioma">
        {LANGS.map(l => <option key={l.code} value={l.code}>{l.short} · {l.label}</option>)}
      </select>
    </label>
  )
}
