// Signed-out layout: top bar, the page, and the footer.
import type { ReactNode } from 'react'
import DemoButton from '../components/DemoButton'
import Footer from '../components/Footer'
import { useApp } from '../state/appContext'

export default function PublicShell({ page }: { page: ReactNode }) {
  const { site } = useApp()
  return (
    <div className="public">
      <header className="public-header">
        <a href="#/" className="brand">{site.product_name}</a>
        <nav aria-label="Main">
          <a href="#/pricing">Pricing</a>
          <a href="#/login">Sign in</a>
          <DemoButton className="btn small" />
          <a href="#/signup" className="btn primary small">Create account</a>
        </nav>
      </header>
      <main id="main" tabIndex={-1} className="public-main">{page}</main>
      <Footer />
    </div>
  )
}
