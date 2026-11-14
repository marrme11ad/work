// Cookie Policy.
import { openCookieSettings } from '../../utils/cookieConsent'
import { useApp } from '../../state/appContext'
import { LegalDocument } from './LegalDocument'

export default function CookiePolicy() {
  const { site } = useApp()
  const a = site.analytics
  return (
    <LegalDocument title="Cookie Policy" version={site.legal_versions.cookies}>
      <p>
        Cookies are small files a website stores in your browser. We use as few as possible, and none for advertising.
      </p>
      <h2>What we use</h2>
      <table>
        <thead><tr><th>Name</th><th>Type</th><th>Purpose</th><th>Duration</th></tr></thead>
        <tbody>
          <tr><td><code>scm_session</code></td><td>Strictly necessary, first party</td><td>Keeps you signed in. Page scripts can't read it.</td><td>14 days (24 hours for the demo)</td></tr>
          <tr><td><code>scm_consent</code></td><td>Strictly necessary, first party</td><td>Remembers your analytics choice, so we don't ask again on every page</td><td>6 months</td></tr>
          <tr><td><code>scm_lang</code></td><td>Preference you set, first party. Kept in your browser's local storage, not a cookie</td>
            <td>Remembers the language you picked (English, Russian or Spanish). It is never stored by us; it is sent along with an Assistant question or a data import only so AI answers come back in that language.</td>
            <td>Until you clear this site's data</td></tr>
          <tr><td><code>scm_sound</code></td><td>Preference you set, first party. Kept in your browser's local storage, not a cookie</td>
            <td>Remembers that you turned the interface sounds off, only if you do. It is never sent to us.</td>
            <td>Until you turn sounds back on or clear this site's data</td></tr>
          {a.enabled && (
            <tr><td>{a.provider} page counts</td><td>Analytics, <b>only with your consent</b></td>
              <td>Counts page visits. It sets no cookies and doesn't store your IP address or track you across sites.
                We don't load any script from {a.provider}: our own code sends the name of the page you opened (for example "pricing")
                to {new URL(a.events_url).host}, and nothing else about the page.</td><td>Not applicable (no cookie)</td></tr>
          )}
        </tbody>
      </table>
      <p>Strictly necessary cookies don't need consent because the Service can't work without them. Everything else is off until you choose to turn it on.</p>

      <h2>Your choices</h2>
      <ul>
        <li>{a.enabled
          ? <>Change your choice at any time in <button className="btn link inline" onClick={openCookieSettings}>Cookie settings</button>. That link is also in every page footer.</>
          : <>We don't currently use analytics, so there's nothing to choose.</>}</li>
        <li>If your browser sends a Global Privacy Control signal, we treat it as a refusal and analytics stays off.</li>
        <li>Your browser settings let you block or delete cookies. If you block strictly necessary ones, you won't be able to sign in.</li>
        <li>We ask again every 6 months, or sooner if this policy changes.</li>
      </ul>
    </LegalDocument>
  )
}
