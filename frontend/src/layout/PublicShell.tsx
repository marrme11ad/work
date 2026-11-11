// Signed-out layout: sticky top bar, the page, and the footer. The landing page runs edge to edge.
import type { ReactNode } from 'react'
import DemoButton from '../components/DemoButton'
import Footer from '../components/Footer'
import { LogoMark } from '../components/Logo'
import ThemeSwitch from '../components/ThemeSwitch'
import { useApp } from '../state/appContext'

export default function PublicShell({ page, fullBleed = false }: { page: ReactNode; fullBleed?: boolean }) {
  const { site } = useApp()
  return (
    <div className="public">
      <header className="public-header">
        <div className="public-header-inner">
          <a href="#/" className="brand-row !p-0">
            <LogoMark size={28} /><span className="brand">{site.product_name}</span>
          </a>
          <nav aria-label="Main">
            <a href="#/pricing" className="max-sm:hidden">Pricing</a>
            <a href="#/login">Sign in</a>
            <span className="max-md:hidden"><DemoButton className="btn small" /></span>
            <a href="#/signup" className="btn primary small">Create account</a>
            <span className="max-sm:hidden"><ThemeSwitch /></span>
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
