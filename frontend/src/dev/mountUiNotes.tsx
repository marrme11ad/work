// Development only: adds the "UI notes" tool (UiNotes.tsx) to the page in its own React root, apart from the app.
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import UiNotes from './UiNotes'

export function mountUiNotes() {
  if (document.querySelector('[data-ui-notes-host]')) return
  const host = document.createElement('div')
  host.setAttribute('data-ui-notes-host', '')
  document.body.appendChild(host)
  createRoot(host).render(<StrictMode><UiNotes /></StrictMode>)
}
