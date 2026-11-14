// Browser entry point: mounts the app.
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'
import App from './App.tsx'
import { moveToOwnArea } from './lib/areas'
import { initTheme } from './lib/theme'
import { installButtonTaps } from './utils/sound'

// A page of the other part (website or app) is opened at that part's address first (lib/areas.ts).
if (!moveToOwnArea()) {
  initTheme()
  installButtonTaps()
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
}
