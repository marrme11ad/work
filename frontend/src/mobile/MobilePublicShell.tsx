// The phone app's layout for pages outside the app itself (sign-in, pricing, legal pages): a slim top bar with a
// back button, then the page. The welcome screen has no top bar.
import { ChevronLeft } from 'lucide-react'
import type { ReactNode } from 'react'
import LanguageSwitch from '../components/LanguageSwitch'
import { LogoMark } from '../components/Logo'
import ThemeSwitch from '../components/ThemeSwitch'

export default function MobilePublicShell({ page, bare = false }: { page: ReactNode; bare?: boolean }) {
  return (
    <div className="m-public">
      {bare
        ? <div className="m-bare-lang flex items-center gap-2"><ThemeSwitch /><LanguageSwitch /></div>
        : (
          <header className="mobile-top m-topbar">
            <button type="button" className="btn ghost small" onClick={() => (history.length > 1 ? history.back() : (window.location.hash = '#/'))}>
              <ChevronLeft aria-hidden="true" />Back
            </button>
            <a href="#/" className="brand-row !p-0" aria-label="Home"><LogoMark size={24} /></a>
            <LanguageSwitch />
          </header>
        )}
      <main id="main" tabIndex={-1} className="m-public-main">
        <div className="page-enter">{page}</div>
      </main>
    </div>
  )
}
