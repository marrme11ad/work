// The site has one bright theme. There is no dark mode and nothing is stored in the browser for it.

/** Sent on the window if the colours ever change, so charts can re-read them. */
export const THEME_CHANGED = 'scm:theme-changed'

/** Call once before the app draws. Clears any theme a previous version of the site stored. */
export function initTheme() {
  try { localStorage.removeItem('scm_theme') } catch { /* storage blocked: nothing to clear */ }
  document.documentElement.classList.remove('dark')
  document.documentElement.style.colorScheme = 'light'
}
