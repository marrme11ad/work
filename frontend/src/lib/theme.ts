// The site has one bright theme. There is no dark mode and nothing is stored in the browser for it.
//
// THEME_CHANGED is still sent when the colours change (the local-only UI editor in dev/ previews colour edits),
// so charts can re-read their colours.

export type ThemeChoice = 'light' | 'dark'

/** Sent on the window whenever the colours change, so charts can re-read them. */
export const THEME_CHANGED = 'scm:theme-changed'

/** Used only by the local UI editor to preview a colour set; the site itself is always light. */
export function setThemeChoice(choice: ThemeChoice) {
  const root = document.documentElement
  root.classList.toggle('dark', choice === 'dark')
  root.style.colorScheme = 'light'
  window.dispatchEvent(new Event(THEME_CHANGED))
}

/** Call once before the app draws. Clears any theme a previous version of the site stored. */
export function initTheme() {
  try { localStorage.removeItem('scm_theme') } catch { /* storage blocked: nothing to clear */ }
  setThemeChoice('light')
}
