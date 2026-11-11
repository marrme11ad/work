// Cookie and analytics consent banner.
import { useEffect, useState } from 'react'
import { useApp } from '../state/appContext'
import { applyConsent, gpcEnabled, readConsent, saveConsent } from '../utils/cookieConsent'

/** Consent banner. Accept and Reject are equal-weight buttons; no pre-selected toggles; reopenable from the footer. */
export default function CookieBanner() {
  const { site } = useApp()
  const version = site.legal_versions.cookies
  const [open, setOpen] = useState(false)
  const [details, setDetails] = useState(false)
  const [analytics, setAnalytics] = useState(false)

  useEffect(() => {
    if (!site.analytics.enabled) return
    const existing = readConsent(version)
    if (existing) applyConsent(site, existing)
    else if (gpcEnabled()) saveConsent(site, false) // GPC = opt-out; don't ask
    else setOpen(true)
    const reopen = () => {
      setAnalytics(readConsent(version)?.analytics ?? false)
      setDetails(true)
      setOpen(true)
    }
    window.addEventListener('scm:cookie-settings', reopen)
    return () => window.removeEventListener('scm:cookie-settings', reopen)
  }, [site, version])

  if (!open) return null
  const choose = (value: boolean) => { saveConsent(site, value); setOpen(false) }

  return (
    <section className="cookie-banner" role="region" aria-label="Cookie choices">
      <div className="cookie-text">
        <h2>Cookies and analytics</h2>
        <p>
          We use strictly necessary cookies to keep you signed in. With your permission, we'd also
          use {site.analytics.provider}, a cookie-free tool that counts page visits so we can improve the product.
          It doesn't track you across sites or sell data. See our <a href="#/legal/cookies">Cookie Policy</a>.
        </p>
        {details && (
          <fieldset className="cookie-options">
            <legend className="sr-only">Cookie categories</legend>
            <label className="check">
              <input type="checkbox" checked disabled />
              <span><b>Strictly necessary</b> &mdash; sign-in and remembering this choice. Always on.</span>
            </label>
            <label className="check">
              <input type="checkbox" checked={analytics} onChange={e => setAnalytics(e.target.checked)} />
              <span><b>Analytics</b> &mdash; anonymous page-visit counts with {site.analytics.provider}.</span>
            </label>
          </fieldset>
        )}
        {gpcEnabled() && <p className="muted">Your browser sends a Global Privacy Control signal, so analytics stays off.</p>}
      </div>
      <div className="cookie-actions">
        {details ? (
          <button className="btn primary" onClick={() => choose(analytics)}>Save choices</button>
        ) : (
          <>
            <button className="btn primary" onClick={() => choose(true)}>Accept analytics</button>
            <button className="btn primary" onClick={() => choose(false)}>Reject analytics</button>
            <button className="btn link" onClick={() => setDetails(true)}>Choose</button>
          </>
        )}
      </div>
    </section>
  )
}
