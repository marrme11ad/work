// Light / system / dark switch.
import { Monitor, Moon, Sun } from 'lucide-react'
import { useEffect, useState } from 'react'
import { readThemeChoice, setThemeChoice, THEME_CHANGED, type ThemeChoice } from '@/lib/theme'

const OPTIONS: { value: ThemeChoice; label: string; Icon: typeof Sun }[] = [
  { value: 'light', label: 'Light theme', Icon: Sun },
  { value: 'system', label: 'Same as my device', Icon: Monitor },
  { value: 'dark', label: 'Dark theme', Icon: Moon },
]

export default function ThemeSwitch() {
  const [choice, setChoice] = useState(readThemeChoice)
  useEffect(() => {
    const sync = () => setChoice(readThemeChoice()) // another switch on the page (sidebar, mobile sheet) changed it
    window.addEventListener(THEME_CHANGED, sync)
    return () => window.removeEventListener(THEME_CHANGED, sync)
  }, [])
  return (
    <div className="theme-switch" role="group" aria-label="Theme">
      {OPTIONS.map(({ value, label, Icon }) => (
        <button key={value} type="button" aria-pressed={choice === value} aria-label={label} title={label}
                onClick={() => { setThemeChoice(value); setChoice(value) }}>
          <Icon aria-hidden="true" />
        </button>
      ))}
    </div>
  )
}
