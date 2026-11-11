// Light / dark theme. The choice ("system", "light" or "dark") is kept in this browser's local storage
// (key "scm_theme"). It never leaves the browser and is listed in the Cookie Policy.
//
// The effective theme is written to <html> as the class "dark" (or none), which the stylesheet and the
// Tailwind "dark:" variant both read.

export type ThemeChoice = 'system' | 'light' | 'dark'

const KEY = 'scm_theme'
/** Sent on the window whenever the effective theme changes, so charts can re-read their colours. */
export const THEME_CHANGED = 'scm:theme-changed'

const media = () => window.matchMedia('(prefers-color-scheme: dark)')

export function readThemeChoice(): ThemeChoice {
  try {
    const v = localStorage.getItem(KEY)
    return v === 'light' || v === 'dark' ? v : 'system'
  } catch {
    return 'system'
  }
}

function apply(choice: ThemeChoice) {
  const dark = choice === 'dark' || (choice === 'system' && media().matches)
  const root = document.documentElement
  root.classList.toggle('dark', dark)
  root.style.colorScheme = dark ? 'dark' : 'light'
  window.dispatchEvent(new Event(THEME_CHANGED))
}

export function setThemeChoice(choice: ThemeChoice) {
  try {
    if (choice === 'system') localStorage.removeItem(KEY)
    else localStorage.setItem(KEY, choice)
  } catch {
    // Storage blocked (private window): the choice still applies until the page is reloaded.
  }
  apply(choice)
}

/** Call once before the app draws. Follows the operating system while the choice is "system". */
export function initTheme() {
  apply(readThemeChoice())
  media().addEventListener('change', () => { if (readThemeChoice() === 'system') apply('system') })
}
