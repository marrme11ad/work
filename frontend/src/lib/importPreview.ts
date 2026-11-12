// "Look around the app" on the demo of an import: while it is on, every request from this browser tab asks the
// server for the read-only demo copy of the data (api/client.ts adds the header). Per tab, so other people and
// other tabs keep seeing the real data.

const KEY = 'scm-import-preview'
export const PREVIEW_CHANGED = 'scm:import-preview-changed'

export function isPreviewing(): boolean {
  try { return sessionStorage.getItem(KEY) === '1' } catch { return false }
}

export function setPreviewing(on: boolean): void {
  try { if (on) sessionStorage.setItem(KEY, '1'); else sessionStorage.removeItem(KEY) } catch { /* private window */ }
  window.dispatchEvent(new Event(PREVIEW_CHANGED))
}
