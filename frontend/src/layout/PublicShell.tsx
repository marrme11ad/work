// The website's layout (at /): sticky top bar, the page, and the footer. The landing page runs edge to edge.
// Signed-in visitors see an "Open the app" button in place of the sign-in links.
import type { ReactNode } from 'react'
import DemoButton from '../components/DemoButton'
import Footer from '../components/Footer'
import { LogoMark } from '../components/Logo'
import LanguageSwitch from '../components/LanguageSwitch'
import SoundToggle from '../components/SoundToggle'
import ThemeSwitch from '../components/ThemeSwitch'
import { APP_PATH } from '../lib/areas'
import { useApp } from '../state/appContext'

export default function PublicShell({ page, fullBleed = false }: { page: ReactNode; fullBleed?: boolean }) {
  const { site, user } = useApp()
  return (
    <div className="public">
      <header className="public-header">
        <div className="public-header-inner">
          <div className="public-header-left">
            <a href="#/" className="brand-row !p-0 flex-none" aria-label={site.product_name}>
              <LogoMark size={28} /><span className="brand whitespace-nowrap max-[480px]:hidden">{site.product_name}</span>
            </a>
            <nav aria-label="Sections" className="public-links">
              <a href="#/" className="max-xl:hidden" onClick={e => { const el = document.getElementById('how'); if (el) { e.preventDefault(); el.scrollIntoView({ behavior: 'smooth' }) } }}>How it works</a>
              <a href="#/pricing">Pricing</a>
            </nav>
          </div>
          <nav aria-label="Main">
            {user
              ? <a href={APP_PATH} className="btn primary small">Open the app</a>
              : <>
                  <a href="#/login">Sign in</a>
                  <span className="max-xl:hidden"><DemoButton className="btn small ghost" /></span>
                  <a href="#/signup" className="btn solid small">Get started</a>
                </>}
            <LanguageSwitch />
            <span className="max-sm:hidden"><ThemeSwitch /></span>
            <span className="max-sm:hidden"><SoundToggle /></span>
          </nav>
        </div>
      </header>
      <main id="main" tabIndex={-1} className={fullBleed ? 'public-main full-bleed' : 'public-main'}>
        <div className="page-enter">{page}</div>
      </main>
      <Footer />
    </div>
  )
}
