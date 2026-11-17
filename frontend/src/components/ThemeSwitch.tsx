// Light / Dark / System picker: three small icon buttons in one pill. The choice is kept in this browser only.
import { Monitor, Moon, Sun, type LucideIcon } from 'lucide-react'
import { useState } from 'react'
import { setTheme, themeChoice, type ThemeChoice } from '../lib/theme'

const OPTIONS: { id: ThemeChoice; label: string; icon: LucideIcon }[] = [
  { id: 'light', label: 'Light theme', icon: Sun },
  { id: 'dark', label: 'Dark theme', icon: Moon },
  { id: 'system', label: 'Device theme', icon: Monitor },
]

export default function ThemeSwitch() {
  const [choice, setChoice] = useState(themeChoice)
  return (
    <div className="theme-switch" role="radiogroup" aria-label="Theme">
      {OPTIONS.map(({ id, label, icon: Icon }) => (
        <button key={id} type="button" role="radio" aria-checked={choice === id} aria-label={label} title={label}
                className={choice === id ? 'on' : ''} onClick={() => { setTheme(id); setChoice(id) }}>
          <Icon aria-hidden="true" />
        </button>
      ))}
    </div>
  )
}
