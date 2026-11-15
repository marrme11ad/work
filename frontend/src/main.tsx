// Browser entry point: mounts the app.
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'
import App from './App.tsx'
import { moveToOwnArea } from './lib/areas'
import { initTheme } from './lib/theme'
import { installButtonTaps } from './utils/sound'
import { startTranslation } from './i18n'
import { IS_MOBILE_APP, showPhoneFrame } from './lib/target'
import PhoneFrame from './mobile/PhoneFrame'

// A page of the other part (website or app) is opened at that part's address first (lib/areas.ts).
if (!moveToOwnArea()) {
  initTheme()
  startTranslation()
  installButtonTaps()
  // The phone app installs a small service worker (public-mobile/sw.js) so phones can add it to the home screen
  if (IS_MOBILE_APP && 'serviceWorker' in navigator && window.isSecureContext) void navigator.serviceWorker.register('/sw.js')
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      {showPhoneFrame() ? <PhoneFrame /> : <App />}
    </StrictMode>,
  )
}
