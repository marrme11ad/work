// Site footer: legal links, cookie settings and business details.
import { useApp } from '../state/appContext'
import { openCookieSettings } from '../utils/cookieConsent'
import { LogoMark } from './Logo'
import ThemeSwitch from './ThemeSwitch'

export default function Footer() {
  const { site } = useApp()
  const b = site.business
  return (
    <footer className="site-footer">
      <div className="site-footer-inner">
        <div className="flex flex-col gap-2">
          <span className="flex items-center gap-2 font-semibold text-foreground"><LogoMark size={20} />{site.product_name}</span>
          <p>
            &copy; {new Date().getFullYear()} {b.legal_name} &middot; {b.address} &middot; <a href={`mailto:${b.support_email}`}>{b.support_email}</a>
          </p>
        </div>
        <nav aria-label="Legal">
          <a href="#/legal/terms">Terms of Service</a>
          <a href="#/legal/privacy">Privacy Policy</a>
          <a href="#/legal/cookies">Cookie Policy</a>
          <a href="#/legal/refunds">Refund Policy</a>
          <a href="#/legal/dpa">Data Processing Addendum</a>
          <a href="#/legal/company">Company information</a>
          <a href="#/privacy-request">Privacy request / delete my data</a>
          {site.analytics.enabled && <button className="btn link" onClick={openCookieSettings}>Cookie settings</button>}
        </nav>
        {/* Phones have no room for the theme picker in the top bar */}
        <div className="sm:hidden"><ThemeSwitch /></div>
      </div>
    </footer>
  )
}
