// Light, dark or "system" (follow the device). The choice is kept in this browser only (key "scm_theme").
// The colours are two sets of CSS variables in styles.css: :root (light) and :root[data-theme=dark]. This file
// sets data-theme on <html> before the app draws, follows the device while the choice is "system", and tells
// charts (hooks/useThemeColors.ts) when the colours change. The server's CSP allows no inline scripts, so before
// this runs the empty page takes its background from the device setting (see the end of the :root block).

export type ThemeChoice = 'light' | 'dark' | 'system'
export const THEME_CHOICES: ThemeChoice[] = ['light', 'dark', 'system']

/** Sent on the window whenever the colours change, so charts can re-read them. */
export const THEME_CHANGED = 'scm:theme-changed'
const KEY = 'scm_theme'
const darkQuery = () => window.matchMedia('(prefers-color-scheme: dark)')

export function themeChoice(): ThemeChoice {
  try {
    const saved = localStorage.getItem(KEY)
    if (saved === 'light' || saved === 'dark' || saved === 'system') return saved
  } catch { /* storage blocked: follow the device */ }
  return 'system'
}

function apply(choice: ThemeChoice) {
  const dark = choice === 'dark' || (choice === 'system' && darkQuery().matches)
  const root = document.documentElement
  // No colour transitions during the switch, so every surface changes in the same frame
  root.classList.add('theme-switching')
  requestAnimationFrame(() => requestAnimationFrame(() => root.classList.remove('theme-switching')))
  root.dataset.theme = dark ? 'dark' : 'light'
  root.style.colorScheme = dark ? 'dark' : 'light'
  window.dispatchEvent(new Event(THEME_CHANGED))
}

export function setTheme(choice: ThemeChoice) {
  try {
    if (choice === 'system') localStorage.removeItem(KEY)
    else localStorage.setItem(KEY, choice)
  } catch { /* storage blocked: the choice lasts until the page closes */ }
  apply(choice)
}

/** Call once before the app draws. */
export function initTheme() {
  apply(themeChoice())
  darkQuery().addEventListener('change', () => { if (themeChoice() === 'system') apply('system') })
}
