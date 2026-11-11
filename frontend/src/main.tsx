// Browser entry point: mounts the app.
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'
import App from './App.tsx'
import { initTheme } from './lib/theme'

initTheme()

// "UI notes" (click a part of the page to ask for a change): development only, left out of production builds.
if (import.meta.env.DEV) import('./dev/mountUiNotes').then(m => m.mountUiNotes())

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
